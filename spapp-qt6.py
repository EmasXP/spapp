#!/usr/bin/env python3

# https://gitlab.com/hxss-linux/desktop-notify ?

# sudo zypper install dbus-1-devel
# sudo zypper install glib2-devel
# sudo zypper install python3-devel

import sys
import argparse
from typing import Optional, Union
import webbrowser
from PyQt6.QtCore import QObject, QSettings, QSize, QTimer, QUrl
from PyQt6.QtWebEngineCore import (
    QWebEngineDesktopMediaRequest,
    QWebEngineNotification,
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QListView,
    QPushButton,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from PyQt6.QtGui import QDesktopServices, QIcon, QKeySequence, QShortcut
import os


def setup_qt_dictionary_path():
    if "QTWEBENGINE_DICTIONARIES_PATH" in os.environ:
        return
    search_dirs = [
        "/usr/share/qt6/qtwebengine_dictionaries",
        "/usr/share/qt5/qtwebengine_dictionaries",
        "/usr/share/chromium/dictionaries",
        "/usr/share/hunspell-bdic",
        os.path.expanduser("~/.local/share/qtwebengine_dictionaries"),
    ]
    for d in search_dirs:
        if os.path.isdir(d) and any(f.endswith(".bdic") for f in os.listdir(d)):
            os.environ["QTWEBENGINE_DICTIONARIES_PATH"] = d
            break


def parse_spell_languages(langs_arg: Optional[list[str]]) -> Optional[list[str]]:
    if langs_arg:
        result = []
        for item in langs_arg:
            for part in item.split(","):
                part = part.strip()
                if part and part not in result:
                    result.append(part)
        if result:
            return result
    env_langs = os.environ.get("SPAPP_SPELL_LANGUAGES")
    if env_langs:
        result = [p.strip() for p in env_langs.replace(";", ",").split(",") if p.strip()]
        if result:
            return result
    return None


def create_custom_profile(
    cache_path: Optional[str] = None,
    persistent_path: Optional[str] = None,
    enable_spellcheck: bool = True,
    spell_languages: Optional[list[str]] = None,
) -> QWebEngineProfile:
    profile = QWebEngineProfile("spapp_profile")

    if cache_path is not None:
        profile.setCachePath(cache_path)
    if persistent_path is not None:
        profile.setPersistentStoragePath(persistent_path)
    profile.setPersistentCookiesPolicy(
        QWebEngineProfile.PersistentCookiesPolicy.AllowPersistentCookies
    )

    profile.setSpellCheckEnabled(enable_spellcheck)
    if enable_spellcheck and spell_languages:
        profile.setSpellCheckLanguages(spell_languages)

    return profile


class ScreenShareDialog(QDialog):
    def __init__(
        self,
        request: QWebEngineDesktopMediaRequest,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.request = request
        self.setWindowTitle("Share your screen")
        self.resize(480, 360)

        layout = QVBoxLayout(self)

        self.tabs = QTabWidget(self)

        self.screens_view = QListView()
        self.screens_model = request.screensModel()
        if self.screens_model:
            self.screens_view.setModel(self.screens_model)
            self.screens_view.doubleClicked.connect(self._on_accept)
            self.tabs.addTab(self.screens_view, "Screens")

        self.windows_view = QListView()
        self.windows_model = request.windowsModel()
        if self.windows_model:
            self.windows_view.setModel(self.windows_model)
            self.windows_view.doubleClicked.connect(self._on_accept)
            self.tabs.addTab(self.windows_view, "Windows")

        layout.addWidget(self.tabs)

        self.button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.button_box.accepted.connect(self._on_accept)
        self.button_box.rejected.connect(self._on_reject)
        layout.addWidget(self.button_box)

        # Select first item by default if available
        if self.screens_model and self.screens_model.rowCount() > 0:
            self.screens_view.setCurrentIndex(self.screens_model.index(0, 0))
        elif self.windows_model and self.windows_model.rowCount() > 0:
            self.windows_view.setCurrentIndex(self.windows_model.index(0, 0))

    def _on_accept(self):
        current_widget = self.tabs.currentWidget()
        if current_widget == self.screens_view:
            idx = self.screens_view.currentIndex()
            if idx.isValid():
                self.request.selectScreen(idx)
                self.accept()
                return
        elif current_widget == self.windows_view:
            idx = self.windows_view.currentIndex()
            if idx.isValid():
                self.request.selectWindow(idx)
                self.accept()
                return
        self.request.cancel()
        self.reject()

    def _on_reject(self):
        self.request.cancel()
        self.reject()

    def closeEvent(self, event):
        self.request.cancel()
        super().closeEvent(event)


class ExternalLinkPage(QWebEnginePage):
    def __init__(self, profile: QWebEngineProfile, parent: Optional[QObject] = None):
        super().__init__(profile, parent)
        self._handled = False
        self.urlChanged.connect(self._on_url_changed)

    def _handle_url(self, url: QUrl) -> bool:
        if self._handled:
            return False
        if url.isValid() and url.toString() != "about:blank":
            self._handled = True
            try:
                QDesktopServices.openUrl(url)
            except Exception as e:
                print("Failed to open external link:", e)
            QTimer.singleShot(0, self.deleteLater)
            return True
        return False

    def acceptNavigationRequest(self, url: QUrl, nav_type, is_main_frame: bool) -> bool:
        if self._handle_url(url):
            return False
        return True

    def _on_url_changed(self, url: QUrl):
        self._handle_url(url)


class CustomWebEnginePage(QWebEnginePage):
    def __init__(self, browser: "Browser", *args, **kwargs):
        super(CustomWebEnginePage, self).__init__(
            browser.app.profile, browser, *args, **kwargs
        )
        self.browser = browser
        self.featurePermissionRequested.connect(self.set_feature_permission)
        self.desktopMediaRequested.connect(self._on_desktop_media_requested)

        settings = self.settings()
        if not settings:
            raise RuntimeError("Failed to get settings from QWebEnginePage")

        settings.setAttribute(
            QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False
        )
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.WebRTCPublicInterfacesOnly, False
        )
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.ScreenCaptureEnabled, True
        )

    def _on_desktop_media_requested(self, request: QWebEngineDesktopMediaRequest):
        dialog = ScreenShareDialog(request, self.browser)
        dialog.exec()

    def createWindow(self, _):
        if getattr(self.browser.app, "open_external", False):
            return ExternalLinkPage(self.profile(), self)
        return self.browser.app.add_tab().page()

    def certificateError(self, error):
        # WARNING: Ignoring all certificate errors is a security risk (MITM).
        # Consider restricting this to specific URLs if needed.
        print(f"Certificate error ignored for: {error.url().toString()}")
        error.ignoreCertificateError()
        return True

    def set_feature_permission(self, origin: QUrl, feature: QWebEnginePage.Feature):
        if feature not in (
            QWebEnginePage.Feature.Notifications,
            QWebEnginePage.Feature.MediaAudioCapture,
            QWebEnginePage.Feature.MediaAudioVideoCapture,
            QWebEnginePage.Feature.MediaVideoCapture,
            QWebEnginePage.Feature.DesktopVideoCapture,
            QWebEnginePage.Feature.DesktopAudioVideoCapture,
            QWebEnginePage.Feature.ClipboardReadWrite,
        ):
            print("Not allowing", feature)
            self.setFeaturePermission(
                origin, feature, QWebEnginePage.PermissionPolicy.PermissionDeniedByUser
            )
            return

        self.setFeaturePermission(
            origin, feature, QWebEnginePage.PermissionPolicy.PermissionGrantedByUser
        )


class Browser(QWebEngineView):
    def __init__(self, app: "Spapp", *args, **kwargs):
        super(Browser, self).__init__(app, *args, **kwargs)
        self.app = app
        self.setPage(CustomWebEnginePage(self))
        self.titleChanged.connect(self._title_changed)
        self.urlChanged.connect(self._url_changed)

    def _title_changed(self, name):
        for i in range(self.app.tabs.count()):
            browser = self.app.tabs.widget(i)
            if browser == self:
                self.app.tabs.setTabText(i, name)
                if self.app.tabs.currentIndex() == i:
                    self.app.update_window_title_from_browser(i)
                return

    def _url_changed(self, name):
        for i in range(self.app.tabs.count()):
            browser = self.app.tabs.widget(i)
            if browser == self:
                if self.app.tabs.currentIndex() == i:
                    self.app.update_window_url_from_browser(i)
                return


class SearchBar(QHBoxLayout):
    def __init__(self, app: "Spapp", *args, **kwargs):
        super(SearchBar, self).__init__(*args, **kwargs)
        self.app = app

        self.q = QLineEdit()
        self.addWidget(self.q)
        self.q.textChanged.connect(self._find_next)
        self.q.returnPressed.connect(self._find_next)

        self.find_next = QPushButton("Next")
        self.addWidget(self.find_next)
        self.find_next.pressed.connect(self._find_next)
        self.find_next.setIcon(QIcon.fromTheme("go-down"))

        self.find_previous = QPushButton("Previous")
        self.addWidget(self.find_previous)
        self.find_previous.pressed.connect(self._find_previous)
        self.find_previous.setIcon(QIcon.fromTheme("go-up"))

        self.close = QPushButton("Close")
        self.addWidget(self.close)
        self.close.pressed.connect(self._close)
        self.close.setIcon(QIcon.fromTheme("window-close"))

        self.setContentsMargins(6, 6, 6, 6)
        self.setSpacing(5)

        self.shortcut_close_find = QShortcut(QKeySequence("ESC"), self.q)
        self.shortcut_close_find.activated.connect(self._close)

    def _find_next(self):
        browser: Browser = self.app.tabs.currentWidget()
        page: CustomWebEnginePage = browser.page()
        page.findText(self.q.text())

    def _find_previous(self):
        browser: Browser = self.app.tabs.currentWidget()
        page: CustomWebEnginePage = browser.page()
        page.findText(self.q.text(), QWebEnginePage.FindFlag.FindBackward)

    def _close(self):
        self.app.search_frame.hide()
        browser: Browser = self.app.tabs.currentWidget()
        page: CustomWebEnginePage = browser.page()
        page.findText("")


class Spapp(QWidget):

    def __init__(
        self,
        org_name: str,
        app_name: str,
        icon_path: str,
        url: str,
        tray_icon: Optional[QSystemTrayIcon],
        open_external: bool = False,
        enable_spellcheck: bool = True,
        spell_languages: Optional[list[str]] = None,
    ):
        super().__init__()

        self.org_name = org_name
        self.app_name = app_name
        self.open_external = open_external

        self.settings = QSettings(org_name, app_name)

        self.profile = create_custom_profile(
            enable_spellcheck=enable_spellcheck,
            spell_languages=spell_languages,
        )

        if tray_icon:
            def notification_presenter(notification: QWebEngineNotification) -> None:
                tray_icon.showMessage(notification.title(), notification.message())

            self.profile.setNotificationPresenter(notification_presenter)

        self.toolbar = QHBoxLayout()
        self.toolbar.setContentsMargins(6, 6, 6, 6)
        self.toolbar.setSpacing(5)
        self.url_bar = QLineEdit()
        self.url_bar.setText("")
        self.toolbar.addWidget(self.url_bar)
        self.toolbar_frame = QFrame()
        self.toolbar_frame.setLayout(self.toolbar)
        self.url_bar.returnPressed.connect(self._go_to_url_bar_url)
        self.toolbar_frame.hide()

        self.tabs = QTabWidget(self)

        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(True)
        self.tabs.setTabBarAutoHide(True)

        self.tabs.currentChanged.connect(self.update_window_title_from_browser)
        self.tabs.currentChanged.connect(self.update_window_url_from_browser)
        self.tabs.tabCloseRequested.connect(self.close_current_tab)

        self.add_tab(url)

        self.search = SearchBar(self)
        self.search_frame = QFrame()
        self.search_frame.setLayout(self.search)
        self.search_frame.hide()

        vbox = QVBoxLayout()
        vbox.addWidget(self.tabs)
        vbox.addWidget(self.toolbar_frame)
        vbox.addWidget(self.search_frame)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)

        self.setLayout(vbox)
        self.setWindowTitle(app_name)

        self.shortcut_find = QShortcut(QKeySequence("Ctrl+F"), self)
        self.shortcut_find.activated.connect(self._on_shortcut_find)

        self.shortcut_close_tab = QShortcut(QKeySequence("Ctrl+W"), self)
        self.shortcut_close_tab.activated.connect(self._on_shortcut_close_tab)

        self.shortcut_focus_url_bar = QShortcut(QKeySequence("Ctrl+L"), self)
        self.shortcut_focus_url_bar.activated.connect(self._on_shortcut_focus_url_bar)

        self.shortcut_go_back = QShortcut(QKeySequence("Alt+Left"), self)
        self.shortcut_go_back.activated.connect(self._on_go_back)

        self.shortcut_go_forward = QShortcut(QKeySequence("Alt+Right"), self)
        self.shortcut_go_forward.activated.connect(self._on_go_forward)

        self.shortcut_create_new_tab = QShortcut(QKeySequence("Ctrl+T"), self)
        self.shortcut_create_new_tab.activated.connect(self._on_create_new_tab)

        self.shortcut_refresh = QShortcut(QKeySequence("Ctrl+R"), self)
        self.shortcut_refresh.activated.connect(self._on_refresh)

        self.restore_window_state()

    def restore_window_state(self):
        self.resize(self.settings.value("size", QSize(1200, 900)))
        pos = self.settings.value("pos")
        if pos is not None:
            self.move(pos)
        maximized = self.settings.value("maximized")
        if maximized is not None and int(maximized) == 1:
            self.showMaximized()

    def closeEvent(self, e):
        self.settings.setValue("maximized", 1 if self.isMaximized() else 0)
        if not self.isMaximized():
            self.settings.setValue("size", self.size())
        self.settings.setValue("pos", self.pos())
        for i in range(self.tabs.count()):
            browser = self.tabs.widget(i)
            if browser is not None:
                browser.page().setUrl(QUrl("about:blank"))
                browser.deleteLater()
        self.tabs.close()
        e.accept()

    def add_tab(self, url: Union[None, str, QUrl] = None) -> Browser:
        browser = Browser(self)
        if url:
            if not isinstance(url, QUrl):
                url = QUrl(url)
            browser.load(url)
        i = self.tabs.addTab(browser, "New Tab")
        self.tabs.setCurrentIndex(i)
        return browser

    def update_window_title_from_browser(self, i):
        widget = self.tabs.currentWidget()
        if widget is None:
            return
        title = widget.page().title()
        if self.app_name not in title:
            title += " - " + self.app_name
        self.setWindowTitle(title)

    def update_window_url_from_browser(self, i):
        widget = self.tabs.currentWidget()
        if widget is None:
            return
        url: QUrl = widget.page().url()
        self.url_bar.setText(url.url())

    def close_current_tab(self, i):
        if self.tabs.count() < 2:
            return
        browser = self.tabs.widget(i)
        self.tabs.removeTab(i)
        if browser is not None:
            browser.page().setUrl(QUrl("about:blank"))
            browser.deleteLater()

    def _on_shortcut_close_tab(self):
        self.close_current_tab(self.tabs.currentIndex())

    def _on_shortcut_focus_url_bar(self):
        self.toolbar_frame.show()
        self.url_bar.setFocus()
        self.url_bar.selectAll()

    def _on_shortcut_find(self):
        self.search_frame.show()
        self.search.q.setFocus()

    def _go_to_url_bar_url(self):
        page: CustomWebEnginePage = self.tabs.currentWidget().page()
        url = self.url_bar.text().strip()
        if not url.lower().startswith("https://") and not url.lower().startswith(
            "http://"
        ):
            url = "https://" + url
        page.setUrl(QUrl(url))
        self.toolbar_frame.hide()
        self.tabs.currentWidget().setFocus()

    def _on_go_back(self):
        self.tabs.currentWidget().back()

    def _on_go_forward(self):
        self.tabs.currentWidget().forward()

    def _on_create_new_tab(self):
        self.add_tab()
        self.url_bar.setFocus()

    def _on_refresh(self):
        tab: Browser = self.tabs.currentWidget()
        tab.reload()


def main():
    setup_qt_dictionary_path()

    parser = argparse.ArgumentParser(
        prog="spapp",
        description="Single Purpose Application - Create an app of whatever page",
    )

    parser.add_argument("url")
    parser.add_argument("org_name")
    parser.add_argument("app_name")
    parser.add_argument("desktop_file_name")
    parser.add_argument("icon_path")
    parser.add_argument(
        "--open-external",
        "--use-xdg-open",
        "--external-links",
        "--xdg-open",
        action="store_true",
        dest="open_external",
        help="Open links that would otherwise open in a new tab in the default browser (xdg-open)",
    )
    parser.add_argument(
        "--spell-languages",
        "--spellcheck-languages",
        nargs="+",
        dest="spell_languages",
        help="Spell check language codes (e.g. en_US sv_SE or en_US,sv_SE)",
    )
    parser.add_argument(
        "--no-spellcheck",
        "--disable-spellcheck",
        action="store_false",
        dest="enable_spellcheck",
        default=True,
        help="Disable spell checking",
    )

    args = parser.parse_args()

    app = QApplication(sys.argv)
    app.setOrganizationName(args.org_name)
    app.setDesktopFileName(args.desktop_file_name)
    app.setApplicationName(args.app_name)
    app.setWindowIcon(QIcon(args.icon_path))

    tray_icon = None
    # tray_icon = QSystemTrayIcon(QIcon(args.icon_path), app)
    # tray_icon.show()

    spell_langs = parse_spell_languages(args.spell_languages) if args.enable_spellcheck else None

    window = Spapp(
        args.org_name,
        args.app_name,
        args.icon_path,
        args.url,
        tray_icon,
        open_external=args.open_external,
        enable_spellcheck=args.enable_spellcheck,
        spell_languages=spell_langs,
    )
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
