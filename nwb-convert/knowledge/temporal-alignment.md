# Temporal Alignment

How to put every data stream of a session on one clock. Phase 4 decides which sync pattern applies; this file has
the code for each, with examples from CatalystNeuro conversion repos.

Real examples are copied verbatim from the linked commits. Lines marked `# OUTDATED` or `# BUG` show what the
source did, with the current replacement or the fix in the comment.

## Where alignment happens

When data streams have different clocks or start times, override `temporally_align_data_interfaces()` in the
NWBConverter and correct each stream through its `temporal_alignment` attribute (NeuroConv 0.11.0 or later):

```python
class <ConversionName>NWBConverter(NWBConverter):
    data_interface_classes = dict(...)

    def temporally_align_data_interfaces(self, metadata: dict | None = None, conversion_options: dict | None = None):
        if "Behavior" in self.data_interface_objects:
            time_shift = ...  # offset of the behavior clock from the reference clock, from the Phase 4 sync plan
            self.data_interface_objects["Behavior"].temporal_alignment.shift_times(time_shift)
```

`run_conversion` calls this method. `create_nwbfile` and `add_to_nwbfile` do not, so call it yourself before
either of them. Call it only once per converter, because shifts and remaps add up.

`interface.temporal_alignment` holds one entry for each object that has its own times, such as a recording
segment, an imaging series, a video, or a type of event. `interface.temporal_alignment.keys()` lists them. A
converter has the same attribute with one more level: `converter.temporal_alignment["Behavior"]`.

| Method | When to use |
|--------|-------------|
| `interface.temporal_alignment[key].get_times()` | Read the current times of one object |
| `interface.temporal_alignment.shift_times(delta)` | Move the times by `delta` seconds. Repeated calls add up |
| `interface.temporal_alignment.move_earliest_observation_to(t)` | Move the times so that the first one is at `t` |
| `interface.temporal_alignment.remap_times(local_sync_times=..., reference_sync_times=...)` | Map this clock onto the reference clock through matched sync times |
| `interface.temporal_alignment[key].set_times(times)` | Replace all times of one object with an array of the same length. Sortings do not support it |

`shift_times`, `move_earliest_observation_to`, and `remap_times` act on every object of an interface when called on
`interface.temporal_alignment`, and on one object when called on `interface.temporal_alignment[key]`. Called on
`converter.temporal_alignment`, they act on every interface.

These methods replace `get_original_timestamps`, `get_timestamps`, `set_aligned_timestamps`,
`set_aligned_starting_time`, `set_aligned_segment_starting_times`, and `align_by_interpolation`, which are
deprecated and will be removed in NeuroConv 0.13.0. Do not use them in new code.

## Custom interfaces

NeuroConv has no public class for an interface that can be aligned. `BaseTemporalAlignmentInterface` is
deprecated. Subclass `BaseDataInterface`, hold the alignment component in `self.temporal_alignment`, and take the
times from it when writing:

```python
import numpy as np
from neuroconv import BaseDataInterface
from neuroconv._temporal_alignment import _TemporalAlignment  # private module: check it when updating NeuroConv
from pydantic import FilePath
from pynwb import NWBFile, TimeSeries


class RunningSpeedInterface(BaseDataInterface):
    """Interface for running speed logged as two columns: time (s) and speed (m/s)."""

    def __init__(self, file_path: FilePath):
        super().__init__(file_path=file_path)
        self.temporal_alignment = _TemporalAlignment()
        self.temporal_alignment._add_time_bearing_object(key="running_speed", get_native_times=self._read_times)

    def _read_times(self) -> np.ndarray:
        return np.loadtxt(self.source_data["file_path"], delimiter=",", usecols=0)

    def add_to_nwbfile(self, nwbfile: NWBFile, metadata: dict | None = None, stub_test: bool = False):
        end = 100 if stub_test else None
        speed = np.loadtxt(self.source_data["file_path"], delimiter=",", usecols=1)
        times = self.temporal_alignment["running_speed"].get_times()  # native times plus any correction
        nwbfile.add_acquisition(
            TimeSeries(name="running_speed", description="...", data=speed[:end], unit="m/s", timestamps=times[:end])
        )
```

An interface without `temporal_alignment` is not included when a method is called on
`converter.temporal_alignment`. NeuroConv only warns about it, so its data stay on their own clock.

## TTL pulses

Use NeuroConv's events interfaces for edge detection and `remap_times` for alignment instead of thresholding and
interpolating by hand.

```python
from neuroconv import NWBConverter
from neuroconv.datainterfaces import SpikeGLXNIDQEventsInterface


class MyConverter(NWBConverter):
    data_interface_classes = dict(NIDQEvents=SpikeGLXNIDQEventsInterface, Behavior=MyBehaviorInterface)

    def temporally_align_data_interfaces(self, metadata=None, conversion_options=None):
        # Rising-edge times on the NIDQ clock
        ttl_times = self.data_interface_objects["NIDQEvents"].get_event_times("trial_start")

        # The same events as logged on the behavior clock
        behavior_sync_times = ...
        assert len(ttl_times) == len(behavior_sync_times), "Match the pulses before aligning"
        self.data_interface_objects["Behavior"].temporal_alignment.remap_times(
            local_sync_times=behavior_sync_times, reference_sync_times=ttl_times
        )
```

`event_extraction_configuration` in the `source_data` names each type of event and says how to detect it:

```python
source_data["NIDQEvents"] = dict(
    folder_path=str(spikeglx_folder_path),
    event_extraction_configuration={
        # Digital line 2 of the word XD0
        "camera_frame": {
            "event_source": "XD0",
            "event_detection": {"lines": [2], "on_change": {"onset": "rising"}},
        },
        # A pulse recorded on the analog channel XA2, cut halfway between its low and high values
        "trial_start": {
            "event_source": "XA2",
            "signal_conditioning": {"binarize": "midpoint"},
            "event_detection": {"on_change": {"onset": "rising"}},
        },
    },
)
```

- `SpikeGLXNIDQEventsInterface.get_available_event_sources(folder_path=...)` lists the sources of a recording.
- Use `{"onset": "rising", "end": "falling"}` to write each pulse with its duration.
- `"midpoint"` is halfway between the minimum and maximum of the recording. On a noisy channel it can report many
  false edges, so compare the number of events with the number of pulses you expect. To set the threshold yourself,
  use `{"stored_value": value}`, in the integer units of the file.
- The interface also writes these events to the NWB file. This is usually wanted, because it keeps a record of the
  sync signal.
- Events interfaces for other systems have the same `get_event_times` method. They are listed in the `events`
  category of `knowledge/neuroconv-interfaces.yaml`.

For a system with no events interface, read the trace and pass it to
`neuroconv.tools.signal_processing.get_rising_frames_from_ttl(trace, threshold=None)` (or
`get_falling_frames_from_ttl`). It returns frame indices. Index the stream's timestamps with them
(`timestamps[rising_frames]`) so the stream's start time is kept. The threshold defaults to the trace mean.

## Starting time offset

```python
interface.temporal_alignment.shift_times(offset_seconds)
```

Real example: cai-lab-to-nwb's Miniscope timestamps can start below zero. The converter moves the session start
time back by that amount in `get_metadata` and shifts every stream forward by the same amount. The example uses
the deprecated methods and shifts each interface separately. With `temporal_alignment`, the whole
`temporally_align_data_interfaces` method is:

```python
    def temporally_align_data_interfaces(self, metadata: dict | None = None, conversion_options: dict | None = None):
        if "MiniscopeImaging" in self.data_interface_objects:
            imaging_alignment = self.data_interface_objects["MiniscopeImaging"].temporal_alignment
            first_time = min(imaging_alignment[key].get_times()[0] for key in imaging_alignment.keys())
            if first_time < 0.0:
                self.temporal_alignment.shift_times(-first_time)  # every interface of the converter
```

Source: https://github.com/catalystneuro/cai-lab-to-nwb/blob/a37dadafecaec507669c25baa705333460e0f48d/src/cai_lab_to_nwb/zaki_2024/zaki_2024_nwbconverter.py#L22-L100

```python
class Zaki2024NWBConverter(NWBConverter):
    # ...
    def get_metadata(self) -> DeepDict:
        metadata = super().get_metadata()

        if "MiniscopeImaging" in self.data_interface_objects:
            imaging_interface = self.data_interface_objects["MiniscopeImaging"]
            # OUTDATED: get_original_timestamps is deprecated; use imaging_interface.temporal_alignment[key].get_times()
            imaging_timestamps = imaging_interface.get_original_timestamps()
            # If the first timestamp in the imaging data is negative, adjust the session start time
            # to ensure all timestamps are positive. This is done by shifting the session start time
            # backward by the absolute value of the negative timestamp.
            if imaging_timestamps[0] < 0.0:
                time_shift = timedelta(seconds=abs(imaging_timestamps[0]))
                session_start_time = imaging_interface.get_metadata()["NWBFile"]["session_start_time"]
                metadata["NWBFile"].update(session_start_time=session_start_time - time_shift)
        return metadata

    # OUTDATED: get_original_timestamps, set_aligned_timestamps and set_aligned_starting_time are deprecated; use the version above
    def temporally_align_data_interfaces(self, metadata: dict | None = None, conversion_options: dict | None = None):
        if "MiniscopeImaging" in self.data_interface_objects:
            imaging_interface = self.data_interface_objects["MiniscopeImaging"]
            imaging_timestamps = imaging_interface.get_original_timestamps()
            # Align the starting times of all data interfaces when the imaging data's first timestamp is negative.
            # This is done by calculating a time shift based on the absolute value of the first negative timestamp.
            # The time shift is applied to all relevant data interfaces to ensure temporal alignment.
            if imaging_timestamps[0] < 0.0:
                time_shift = abs(imaging_timestamps[0])
                imaging_interface.set_aligned_timestamps(imaging_timestamps + time_shift)
                if "MinianSegmentation" in self.data_interface_objects:
                    segmentation_interface = self.data_interface_objects["MinianSegmentation"]
                    segmentation_timestamps = segmentation_interface.get_original_timestamps()
                    segmentation_interface.set_aligned_timestamps(segmentation_timestamps + time_shift)

                # if "MinianMotionCorrection" in self.data_interface_objects:
                #     motion_correction_interface = self.data_interface_objects["MinianMotionCorrection"]
                #     motion_correction_timestamps = motion_correction_interface.get_original_timestamps()
                #     motion_correction_interface.set_aligned_timestamps(motion_correction_timestamps + time_shift)

                if "SleepClassification" in self.data_interface_objects:
                    sleep_classification_interface = self.data_interface_objects["SleepClassification"]
                    start_times, stop_times, sleep_states = sleep_classification_interface.get_sleep_states_times()
                    start_times += time_shift
                    stop_times += time_shift
                    sleep_classification_interface.set_aligned_interval_times(
                        start_times=start_times, stop_times=stop_times
                    )
                if "EDFSignals" in self.data_interface_objects:
                    edf_signals_interface = self.data_interface_objects["EDFSignals"]
                    edf_signals_interface.set_aligned_starting_time(time_shift)

                if "FreezingBehavior" in self.data_interface_objects:
                    freezing_behavior_interface = self.data_interface_objects["FreezingBehavior"]
                    start_times, stop_times = freezing_behavior_interface.get_interval_times()
                    start_times += time_shift
                    stop_times += time_shift
                    freezing_behavior_interface.set_aligned_interval_times(
                        start_times=start_times, stop_times=stop_times
                    )
                    starting_time = freezing_behavior_interface.get_starting_time()
                    freezing_behavior_interface.set_aligned_starting_time(starting_time + time_shift)

                if "Video" in self.data_interface_objects:
                    video_interface = self.data_interface_objects["Video"]
                    video_timestamps = video_interface.get_original_timestamps()
                    # BUG: get_original_timestamps returns a list with one array per video file, so adding a float raises TypeError; use [timestamps + time_shift for timestamps in video_timestamps]
                    aligned_video_timestamps = video_timestamps + time_shift
                    video_interface.set_aligned_timestamps(aligned_video_timestamps)
```

## Interpolation between clocks

```python
interface.temporal_alignment.remap_times(
    local_sync_times=sync_times_in_this_clock,
    reference_sync_times=sync_times_in_reference_clock,
)
```

`local_sync_times` must be on the clock that `get_times()` currently reports. If the interface was already shifted,
shift the sync times by the same amount.

By default this uses `np.interp`, so times outside the range of the sync times are clamped to the first or last
reference value. To extrapolate instead, pass a function that takes the times, the local sync times, and the
reference sync times:

```python
from scipy.interpolate import interp1d


def extrapolate(times, local_sync_times, reference_sync_times):
    return interp1d(local_sync_times, reference_sync_times, fill_value="extrapolate")(times)


interface.temporal_alignment.remap_times(
    local_sync_times=sync_times_in_this_clock,
    reference_sync_times=sync_times_in_reference_clock,
    interpolation_function=extrapolate,
)
```

Real example: reimer-arenkiel-lab-to-nwb maps treadmill times from the behavior clock onto the odor clock through
the imaging frame times both clocks recorded. It uses `interp1d` with `fill_value="extrapolate"`, so times outside
the sync range are extrapolated instead of clamped.

Source: https://github.com/catalystneuro/reimer-arenkiel-lab-to-nwb/blob/ac8f1208c990f44c59c58214c26a93965f5ff6c7/src/reimer_arenkiel_lab_to_nwb/dj_utils.py#L37-L58

```python
def add_treadmill(nwbfile: NWBFile, key: dict = None, verbose: bool = False) -> None:
    """Fetch treadmill data and synchronize to odor clock using linear interpolation with extrapolation"""

    if verbose:
        print(f"Adding treadmill data for {key}")

    restriction = odor.MesoMatch & key

    odor_scan_times = (odor.OdorSync & restriction).fetch1("frame_times")
    beh_scan_times = (stimulus.BehaviorSync & restriction).fetch1("frame_times")
    beh_tread_times, tread_vel, tread_raw = (treadmill.Treadmill & restriction).fetch1(
        "treadmill_time", "treadmill_vel", "treadmill_raw"
    )

    if verbose:
        if len(odor_scan_times) != len(beh_scan_times):
            print(f"Length of odor scan times: {len(odor_scan_times)}")
            print(f"Length of behavior scan times: {len(beh_scan_times)}")
    beh_odor_interp = interp1d(
        beh_scan_times, odor_scan_times[: len(beh_scan_times)], kind="linear", fill_value="extrapolate"
    )
    odor_tread_times = beh_odor_interp(beh_tread_times)
```

## Behavior logged per imaging frame

Use the imaging frame times as the time base: write the behavior with `starting_time=0.0` and the frame rate.

Real example: giocomo-lab-to-nwb (Plitt 2021) computes the rate from the time column of a pickled VR DataFrame,
converts centimeters to meters, and writes behavior and stimulus columns to separate places.

Source: https://github.com/catalystneuro/giocomo-lab-to-nwb/blob/a096cdea15291f77793ca334de1eaaa762685c58/giocomo_lab_to_nwb/ophys/giocomovrdatainterface.py#L17-L138

```python
class GiocomoVRInterface(BaseDataInterface):
    # ...
    # OUTDATED: BaseDataInterface.run_conversion now writes a file; the method that adds data to an NWBFile is add_to_nwbfile(self, nwbfile, metadata)
    def run_conversion(self, nwbfile: NWBFile, metadata: dict = None, overwrite: bool = False):
        # ...
        start_time = 0.0
        rate = 1/self.data_frame.time.diff().mean()
        beh_ts = []
        for behdict in self.beh_args:
            if 'cm' in behdict['unit']:
                conv = 1e-2
                behdict.update(unit='m')
            else:
                conv = 1
            behdict.update(starting_time=start_time, rate=rate, data=self.data_frame[behdict['name']].to_numpy()*conv)
            beh_ts.append(TimeSeries(**behdict))
        if 'behavior' not in nwbfile.processing:
            beh_mod = nwbfile.create_processing_module('behavior', 'Container for behavior time series')
            beh_mod.add(BehavioralTimeSeries(time_series=beh_ts, name='BehavioralTimeSeries'))
        else:
            beh_mod = nwbfile.processing['behavior']
            if 'BehavioralTimeSeries' not in beh_mod.data_interfaces:
                beh_mod.add(BehavioralTimeSeries(time_series=beh_ts, name='BehavioralTimeSeries'))

        # adding stimulus:
        for inp_kwargs in self.stimulus_args:
            if inp_kwargs['name'] not in nwbfile.stimulus:
                inp_kwargs.update(starting_time=start_time, rate=rate,
                                  data=self.data_frame[inp_kwargs['name']].to_numpy())
                nwbfile.add_stimulus(TimeSeries(**inp_kwargs))
```
