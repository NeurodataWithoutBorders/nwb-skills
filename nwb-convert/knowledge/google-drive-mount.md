# Mounting a Google Drive Folder

Used in Phase 1 (Step 0c) when the user gives a Google Drive folder URL and chooses to mount it.
Do not follow these steps unless the user chose rclone.
rclone mounts the folder as a local read-only filesystem, so files are streamed on demand and the
inspection and conversion code treats them as local files.

## Detect the folder ID

Match any of these URL patterns, with or without query parameters (`?usp=sharing`,
`?resourcekey=...`):
- `https://drive.google.com/drive/folders/<folder_id>`
- `https://drive.google.com/drive/u/<N>/folders/<folder_id>`

The folder ID is the string after `/folders/`.

## Step 1: Install rclone

```bash
which rclone || ls ~/.local/bin/rclone
```

On macOS, only `~/.local/bin/rclone` counts. If rclone is missing, show the user the commands below
for their system and ask whether to install it. If the user says no, or has no administrator rights
on Linux, go back to Step 0c and use a local copy.

- macOS: install the precompiled binary from rclone.org. The Homebrew build of rclone does not
  support mounting on macOS (it is fine for `ls`, `copy`, `config` and other commands).
  ```bash
  VERSION=v1.76.1
  case "$(uname -m)" in
    arm64) ARCH=arm64; SHA256=f8a11796fca19cf93e8f2ea9975c63ce976b48975af3f3ccf734441479eac292 ;;
    x86_64) ARCH=amd64; SHA256=e87e6578a46f1f4fc6c47f06cc998b738c6ef4499ead8409f1a85fef63386213 ;;
  esac
  DOWNLOAD_DIR=$(mktemp -d)
  curl -fL -o "$DOWNLOAD_DIR/rclone.zip" "https://downloads.rclone.org/$VERSION/rclone-$VERSION-osx-$ARCH.zip"
  echo "$SHA256  $DOWNLOAD_DIR/rclone.zip" | shasum -a 256 -c - &&
    unzip -q "$DOWNLOAD_DIR/rclone.zip" -d "$DOWNLOAD_DIR" &&
    mkdir -p ~/.local/bin &&
    cp "$DOWNLOAD_DIR/rclone-$VERSION-osx-$ARCH/rclone" ~/.local/bin/rclone
  ```
  If the checksum does not match, nothing is installed. Tell the user, and do not install the
  file another way. Maintainers: to move to a newer version, change `VERSION` and take both
  checksums from `https://downloads.rclone.org/<version>/SHA256SUMS`.

  `~/.local/bin` is usually not on `PATH` on macOS, and a Homebrew `rclone` may be found first, so
  write `~/.local/bin/rclone` wherever the steps below say `rclone`.
- Linux: `sudo apt install rclone`, or the same package from the distribution's package manager.
  `sudo` asks for a password, which you cannot type, so give the user the command to run in their
  own terminal. Add `fuse3` to it if Step 2 finds FUSE missing. Continue when `which rclone` finds
  it.

## Step 2: FUSE (Linux only)

On Linux, `rclone mount` needs FUSE. Check with `which fusermount3 || which fusermount`; if neither
exists, the user installs it like rclone, with `sudo apt install fuse3`. On macOS, use
`rclone nfsmount` (Step 4), which runs its own NFS server and needs no FUSE.

## Step 3: Configure the Google Drive remote

```bash
rclone listremotes
```

If there is no Drive remote, the user creates one named `gdrive`. For this they need their own
Google client ID, because the one that rclone shares between all its users is being retired. They
create it by following https://rclone.org/drive/#making-your-own-client-id. If they do not want to,
go back to Step 0c and use a local copy.

Give the user this command to run in their own terminal, so that the secret does not become part of
this conversation:
```bash
rclone config create gdrive drive client_id <client ID> client_secret <client secret> scope drive.readonly
```

This opens a browser for Google sign-in. Tell the user:
> A browser window will open for you to authorize rclone to access your Google
> Drive. Please sign in with the Google account that has access to the data folder
> and grant permission.

On a machine without a browser, the user runs `rclone config` there, enters the client ID and
secret, chooses the read-only scope, answers `n` when asked whether to use a web browser, runs the
`rclone authorize` command that it prints on a machine that has a browser and rclone, and pastes
the printed token at the `config_token>` prompt.

Check the remote works:
```bash
rclone about gdrive:
```

## Step 4: Mount the folder

Mount outside the conversion repo; source data never goes in the repo. The mount point must be an
empty directory.

```bash
FOLDER_ID="<folder_id from the URL>"
MOUNT_POINT="$HOME/source_data"
mkdir -p "$MOUNT_POINT"

# macOS
rclone nfsmount "gdrive:" "$MOUNT_POINT" \
  --drive-root-folder-id="$FOLDER_ID" \
  --read-only \
  --vfs-cache-mode full \
  --daemon

# Linux
rclone mount "gdrive:" "$MOUNT_POINT" \
  --drive-root-folder-id="$FOLDER_ID" \
  --read-only \
  --vfs-cache-mode full \
  --daemon
```

- `--drive-root-folder-id`: use the shared folder as the root of the remote
- `--read-only`: prevent writes to Google Drive
- `--vfs-cache-mode full`: cache file contents on local disk as they are read, so repeated reads
  during inspection and conversion do not refetch them and readers that seek work normally
- `--daemon`: run in the background

## Step 5: Verify and record the path

```bash
ls "$HOME/source_data"
mount | grep "$HOME/source_data"
```

Report what is visible:
> I've mounted your Google Drive folder at `~/source_data/`. Here's what I see:
> [file listing]

If the mount is empty or fails, check the folder ID, that the authorized Google account can open
the folder, and that `mount | grep "$HOME/source_data"` lists the mount.

Use the absolute mount path (for example `/home/user/source_data`) as the data directory in every
later phase. Generated scripts reference that path or take it as an argument, never the Drive URL.

Record it in `conversion_notes.md`:
```
- Data source: Google Drive (<original_url>) → mounted at <absolute mount path>
```

## Unmounting

Keep the mount until every session is converted and uploaded (end of Phase 9; the batch conversion
can run there together with the upload). Then unmount:
```bash
# macOS (nfsmount)
umount "$HOME/source_data"

# Linux
fusermount3 -u "$HOME/source_data"   # or fusermount -u on systems with FUSE 2
```
