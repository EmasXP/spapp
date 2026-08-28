# Spapp

Convert any website into a dockable desktop application on Linux.

> Built primarily for my personal use, but if you find it useful too, that makes me happy!

## Frontends / Backends

- **`spapp-gtk3.py`**: Uses GTK3 and WebKit2 (API 4.1). Relies on system GStreamer plugins (`gst-plugins-good`, `ugly`, `libav`), enabling full codec support. This makes it suitable for streaming services.
- **`spapp-qt6.py`**: Uses PyQt6 and QtWebEngine (Chromium). Has WebRTC support, which makes it more suitable for services like Microsoft Teams.

## Dependencies

- For the GTK3 backend, see [requirements-gtk3.txt](requirements-gtk3.txt).
- For the Qt6 backend, see [requirements-qt6.txt](requirements-qt6.txt).

## The .desktop file

The `.desktop` file should be placed in `~/.local/share/applications/`.

Example using the GTK3 backend:

`~/.local/share/applications/DeezerSpapp.desktop`:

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
* `desktop_file_name`: `DeezerSpapp` - Match your `.desktop` file name and `StartupWMClass`. For example `StartupWMClass=DeezerSpapp` and `DeezerSpapp.desktop`. This is not strictly needed, but helps making the applications dockable.
* `icon_path`: `/path/to/deezer-icon.png`

Make sure `spapp-gtk3.py` (and/or `spapp-qt6.py`) is executable (`chmod +x spapp-gtk3.py`).

## Command Line Flags

* `--open-external`, `--use-xdg-open`, `--external-links`, `--xdg-open`: Open links that would otherwise open in a new tab using the default system browser via `xdg-open` instead of creating a new tab inside Spapp.
* `--spell-languages`, `--spellcheck-languages`: Specify one or more language codes for spell checking (e.g. `--spell-languages en_US sv_SE` or `--spell-languages en_US,sv_SE`). Supports dual/multi-language simultaneous checking. If omitted, uses the engine default.
* `--no-spellcheck`, `--disable-spellcheck`: Disable spell checking.

## Environment Variables

* `SPAPP_SPELL_LANGUAGES`: Comma- or space-separated list of spell checking language codes (e.g. `export SPAPP_SPELL_LANGUAGES="en_US,sv_SE"`).

## Installing Spell Checking Dictionaries

Spell checking is enabled by default. To use specific languages, ensure the corresponding dictionary packages are installed on your system.

### GTK3 Backend (Hunspell / Enchant)

The GTK3 frontend uses Enchant and Hunspell dictionaries (located in `/usr/share/hunspell` or `/usr/share/myspell`).

* **Ubuntu / Debian**:
  ```bash
  sudo apt install hunspell-en-us hunspell-sv-se enchant-2
  ```
* **Fedora**:
  ```bash
  sudo dnf install hunspell-en-US hunspell-sv-SE enchant2
  ```
* **Arch Linux**:
  ```bash
  sudo pacman -S hunspell-en_us hunspell-sv enchant
  ```
* **openSUSE**:
  ```bash
  sudo zypper install myspell-en_US myspell-sv_SE enchant-2
  ```

### Qt6 Backend (QtWebEngine `.bdic` Dictionaries)

The Qt6 frontend uses Chromium `.bdic` dictionary files located in `/usr/share/qt6/qtwebengine_dictionaries/` or `~/.local/share/qtwebengine_dictionaries/` (or via `QTWEBENGINE_DICTIONARIES_PATH`).

* **Ubuntu / Debian**:
  ```bash
  sudo apt install qwebengine-dictionaries-common
  ```
* **Arch Linux**: Included with `qt6-webengine` or in `/usr/share/qt6/qtwebengine_dictionaries/`.
* **openSUSE**: Included with Qt6 packages or installed under `/usr/share/qt6/qtwebengine_dictionaries/` (e.g. `en_US.bdic`, `sv_SE.bdic`).
* **Custom / Manual Installation**: You can copy `.bdic` files directly to `~/.local/share/qtwebengine_dictionaries/` or point `QTWEBENGINE_DICTIONARIES_PATH` to any folder containing `.bdic` files.

## Keyboard Shortcuts

* **Alt + Left** - Go back in history
* **Alt + Right** - Go forward in history
* **Ctrl + T** - Open new tab
* **Ctrl + W** - Close current tab
* **Ctrl + L** - Open URL bar
* **Ctrl + F** - Open Find bar
* **Ctrl + R** - Refresh page
* **Escape** - Close find bar / URL bar

