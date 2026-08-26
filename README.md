# Spapp

Single Page Application - Convert any website into a dockable desktop application on Linux.

> Built primarily for my personal use, but if you find it useful too, that makes me happy!

## Frontends / Backends

- **`spapp-gtk3.py` (Recommended for Media/Streaming)**: Uses GTK3 and WebKit2 (API 4.1). Relies on system GStreamer plugins (`gst-plugins-good`, `ugly`, `libav`), enabling full codec support (FLAC, MP3, AAC, H.264) for streaming services like Deezer Hi-Fi, YouTube, etc. Web notifications are shown natively on the Linux desktop via libnotify/DBus.
- **`spapp-qt6.py`**: Uses PyQt6 and QtWebEngine.

## Dependencies

For the GTK3 backend, see [requirements-gtk3.txt](requirements-gtk3.txt).

## The .desktop file

The `.desktop` file should be placed in `~/.local/share/applications/`.

Example using the GTK3 backend:

```desktop
#!/usr/bin/env xdg-open
[Desktop Entry]
Version=1.0
Terminal=false
Type=Application
Name=Deezer (Spapp)
Exec=/path/to/spapp-gtk3.py https://www.deezer.com/us/ Spapp Deezer DeezerSpapp /path/to/deezer-icon.png
Icon=/path/to/deezer-icon.png
StartupWMClass=DeezerSpapp
```

Attributes:

* `url`: `https://www.deezer.com/us/`
* `org_name`: `Spapp` - Organization/namespace name.
* `app_name`: `Deezer` - Application window title.
* `desktop_file_name`: `DeezerSpapp` - Match your `.desktop` file name and `StartupWMClass`.
* `icon_path`: `/path/to/deezer-icon.png`

Make sure `spapp-gtk3.py` (and/or `spapp-qt6.py`) is executable (`chmod +x spapp-gtk3.py`).

## Command Line Flags

* `--open-external`, `--use-xdg-open`, `--external-links`, `--xdg-open`: Open links that would otherwise open in a new tab using the default system browser via `xdg-open` instead of creating a new tab inside Spapp.

## Keyboard Shortcuts

* **Alt + Left** - Go back in history
* **Alt + Right** - Go forward in history
* **Ctrl + T** - Open new tab
* **Ctrl + W** - Close current tab
* **Ctrl + L** - Open URL bar
* **Ctrl + F** - Open Find bar
* **Ctrl + R** - Refresh page
* **Escape** - Close find bar / URL bar

