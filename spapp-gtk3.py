#!/usr/bin/env python3

import argparse
import json
import os
import sys
from typing import Optional, Union
import webbrowser

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("WebKit2", "4.1")
gi.require_version("Pango", "1.0")

try:
    gi.require_version("Notify", "0.7")
    from gi.repository import Notify

    NOTIFY_AVAILABLE = True
except Exception:
    NOTIFY_AVAILABLE = False

from gi.repository import Gdk, GLib, Gtk, Pango, WebKit2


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


def create_web_context(
    org_name: str,
    app_name: str,
    enable_spellcheck: bool = True,
    spell_languages: Optional[list[str]] = None,
) -> WebKit2.WebContext:
    config_dir = os.path.expanduser(f"~/.config/spapp/{org_name}_{app_name}")
    data_dir = os.path.join(config_dir, "data")
    cache_dir = os.path.join(config_dir, "cache")

    os.makedirs(data_dir, exist_ok=True)
    os.makedirs(cache_dir, exist_ok=True)

    data_manager = WebKit2.WebsiteDataManager(
        base_data_directory=data_dir,
        base_cache_directory=cache_dir,
    )

    context = WebKit2.WebContext.new_with_website_data_manager(data_manager)

    cookie_file = os.path.join(data_dir, "cookies.sqlite")
    cookie_manager = context.get_cookie_manager()
    cookie_manager.set_persistent_storage(
        cookie_file, WebKit2.CookiePersistentStorage.SQLITE
    )

    context.set_spell_checking_enabled(enable_spellcheck)
    if enable_spellcheck and spell_languages:
        context.set_spell_checking_languages(spell_languages)

    return context


class SearchBar(Gtk.Box):
    def __init__(self, app: "Spapp"):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self.app = app
        self.set_margin_start(6)
        self.set_margin_end(6)
        self.set_margin_top(6)
        self.set_margin_bottom(6)

        self.entry = Gtk.Entry()
        self.entry.set_placeholder_text("Find in page...")
        self.entry.connect("changed", self._on_search_changed)
        self.entry.connect("activate", self._on_find_next)
        self.pack_start(self.entry, True, True, 0)

        self.btn_next = Gtk.Button.new_from_icon_name("go-down-symbolic", Gtk.IconSize.BUTTON)
        self.btn_next.set_tooltip_text("Next match")
        self.btn_next.connect("clicked", self._on_find_next)
        self.pack_start(self.btn_next, False, False, 0)

        self.btn_prev = Gtk.Button.new_from_icon_name("go-up-symbolic", Gtk.IconSize.BUTTON)
        self.btn_prev.set_tooltip_text("Previous match")
        self.btn_prev.connect("clicked", self._on_find_previous)
        self.pack_start(self.btn_prev, False, False, 0)

        self.btn_close = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.BUTTON)
        self.btn_close.set_tooltip_text("Close search")
        self.btn_close.connect("clicked", self._on_close)
        self.pack_start(self.btn_close, False, False, 0)

    def focus_entry(self):
        self.show()
        for child in self.get_children():
            child.show()
        self.entry.grab_focus()
        self.entry.select_region(0, -1)

    def _on_search_changed(self, entry):
        text = entry.get_text()
        web_view = self.app.get_current_browser()
        if web_view:
            fc = web_view.get_find_controller()
            if text:
                fc.search(
                    text,
                    WebKit2.FindOptions.CASE_INSENSITIVE | WebKit2.FindOptions.WRAP_AROUND,
                    1000,
                )
            else:
                fc.search_finish()

    def _on_find_next(self, widget):
        web_view = self.app.get_current_browser()
        if web_view:
            fc = web_view.get_find_controller()
            fc.search_next()

    def _on_find_previous(self, widget):
        web_view = self.app.get_current_browser()
        if web_view:
            fc = web_view.get_find_controller()
            fc.search_previous()

    def _on_close(self, widget):
        self.hide()
        web_view = self.app.get_current_browser()
        if web_view:
            fc = web_view.get_find_controller()
            fc.search_finish()


class Browser(WebKit2.WebView):
    def __init__(self, app: "Spapp", related_view: Optional[WebKit2.WebView] = None, *args, **kwargs):
        if related_view:
            kwargs["related_view"] = related_view
        elif hasattr(app, "web_context"):
            kwargs["web_context"] = app.web_context

        super().__init__(*args, **kwargs)
        self.app = app

        settings = self.get_settings()
        settings.set_enable_developer_extras(True)
        settings.set_enable_media_stream(True)
        settings.set_enable_media_capabilities(True)
        settings.set_enable_webrtc(True)
        settings.set_allow_modal_dialogs(True)
        settings.set_enable_html5_local_storage(True)
        settings.set_enable_html5_database(True)

        self.connect("notify::title", self._on_title_changed)
        self.connect("notify::uri", self._on_uri_changed)
        self.connect("permission-request", self._on_permission_request)
        self.connect("show-notification", self._on_show_notification)
        self.connect("load-failed-with-tls-errors", self._on_load_failed_with_tls_errors)
        self.connect("create", self._on_create)

    def _on_load_failed_with_tls_errors(self, web_view, failing_uri, certificate, errors):
        from urllib.parse import urlparse
        host = urlparse(failing_uri).netloc
        if host:
            web_view.get_context().allow_tls_certificate_for_host(certificate, host)
            GLib.idle_add(web_view.load_uri, failing_uri)
        return True

    def _on_title_changed(self, web_view, param):
        title = self.get_title() or self.get_uri() or "New Tab"
        self.app.on_browser_title_changed(self, title)

    def _on_uri_changed(self, web_view, param):
        uri = self.get_uri() or ""
        self.app.on_browser_uri_changed(self, uri)

    def _on_permission_request(self, web_view, request):
        request.allow()
        return True

    def _on_show_notification(self, web_view, notification):
        title = notification.get_title() or self.app.app_name
        body = notification.get_body() or ""
        self.app.present_notification(title, body)
        return True

    def _on_create(self, web_view, navigation_action):
        if getattr(self.app, "open_external", False):
            req = navigation_action.get_request() if navigation_action else None
            uri = req.get_uri() if req else None
            if uri and uri != "about:blank":
                try:
                    webbrowser.open(uri)
                except Exception as e:
                    print("Failed to open external link:", e)
                return None
            else:
                temp_view = WebKit2.WebView.new_with_context(self.app.web_context)

                def _on_decide_policy(v, decision, decision_type):
                    if decision_type == WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
                        nav_act = decision.get_navigation_action()
                        target_req = nav_act.get_request() if nav_act else None
                        target_uri = target_req.get_uri() if target_req else None
                        if target_uri and target_uri != "about:blank":
                            try:
                                webbrowser.open(target_uri)
                            except Exception as e:
                                print("Failed to open external link:", e)
                            decision.ignore()
                            v.destroy()
                            return True
                    return False

                temp_view.connect("decide-policy", _on_decide_policy)
                return temp_view

        return self.app.add_tab(related_view=web_view)


class Spapp(Gtk.Window):
    def __init__(
        self,
        org_name: str,
        app_name: str,
        icon_path: str,
        initial_url: str,
        open_external: bool = False,
        enable_spellcheck: bool = True,
        spell_languages: Optional[list[str]] = None,
    ):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)

        self.org_name = org_name
        self.app_name = app_name
        self.icon_path = icon_path
        self.open_external = open_external

        if os.path.exists(icon_path):
            self.set_icon_from_file(icon_path)

        self.set_title(app_name)

        if NOTIFY_AVAILABLE:
            try:
                Notify.init(self.app_name)
            except Exception as e:
                print("Failed to initialize libnotify:", e)

        self.web_context = create_web_context(
            org_name,
            app_name,
            enable_spellcheck=enable_spellcheck,
            spell_languages=spell_languages,
        )

        # Layout setup
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(vbox)

        # Notebook for tabs
        self.notebook = Gtk.Notebook()
        self.notebook.set_scrollable(True)
        self.notebook.connect("switch-page", self._on_tab_changed)
        vbox.pack_start(self.notebook, True, True, 0)

        # Toolbar / URL bar
        self.url_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self.url_box.set_margin_start(6)
        self.url_box.set_margin_end(6)
        self.url_box.set_margin_top(6)
        self.url_box.set_margin_bottom(6)

        self.url_entry = Gtk.Entry()
        self.url_entry.connect("activate", self._go_to_url)
        self.url_box.pack_start(self.url_entry, True, True, 0)
        vbox.pack_start(self.url_box, False, False, 0)
        self.url_box.set_no_show_all(True)
        self.url_box.hide()

        # Search bar
        self.search_bar = SearchBar(self)
        vbox.pack_start(self.search_bar, False, False, 0)
        self.search_bar.set_no_show_all(True)
        self.search_bar.hide()

        self.connect("key-press-event", self._on_key_press)
        self.connect("delete-event", self._on_delete_event)

        self.config_dir = os.path.expanduser(f"~/.config/spapp/{org_name}_{app_name}")
        os.makedirs(self.config_dir, exist_ok=True)
        self.config_path = os.path.join(
            self.config_dir, "window_state.json"
        )

        self.restore_window_state()
        self.add_tab(initial_url)

    def get_current_browser(self) -> Optional[Browser]:
        page_num = self.notebook.get_current_page()
        if page_num >= 0:
            return self.notebook.get_nth_page(page_num)
        return None

    def add_tab(
        self, url: Optional[str] = None, related_view: Optional[WebKit2.WebView] = None
    ) -> Browser:
        browser = Browser(self, related_view=related_view)
        browser.show()

        label_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        label_text = Gtk.Label(label="New Tab")
        label_text.set_ellipsize(Pango.EllipsizeMode.END)
        label_text.set_xalign(0.0)
        label_text.set_width_chars(10)

        close_btn = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU)
        close_btn.set_relief(Gtk.ReliefStyle.NONE)
        close_btn.set_focus_on_click(False)

        label_box.pack_start(label_text, True, True, 0)
        label_box.pack_start(close_btn, False, False, 0)
        label_box.show_all()

        page_num = self.notebook.append_page(browser, label_box)
        self.notebook.set_tab_reorderable(browser, True)
        self.notebook.child_set_property(browser, "tab-expand", True)

        close_btn.connect("clicked", lambda w: self.close_tab_by_widget(browser))

        if url:
            if not url.lower().startswith("http://") and not url.lower().startswith("https://"):
                url = "https://" + url
            browser.load_uri(url)

        self._update_tab_bar_visibility()
        self.notebook.set_current_page(page_num)
        return browser

    def close_tab_by_widget(self, browser: Browser):
        if self.notebook.get_n_pages() <= 1:
            return
        page_num = self.notebook.page_num(browser)
        if page_num >= 0:
            self.notebook.remove_page(page_num)
            browser.destroy()
        self._update_tab_bar_visibility()

    def _update_tab_bar_visibility(self):
        count = self.notebook.get_n_pages()
        self.notebook.set_show_tabs(count > 1)

    def on_browser_title_changed(self, browser: Browser, title: str):
        page_num = self.notebook.page_num(browser)
        if page_num >= 0:
            tab_label_box = self.notebook.get_tab_label(browser)
            if tab_label_box:
                children = tab_label_box.get_children()
                if children and isinstance(children[0], Gtk.Label):
                    children[0].set_text(title)
                    children[0].set_tooltip_text(title)

        if self.get_current_browser() == browser:
            window_title = title if self.app_name in title else f"{title} - {self.app_name}"
            self.set_title(window_title)

    def on_browser_uri_changed(self, browser: Browser, uri: str):
        if self.get_current_browser() == browser:
            self.url_entry.set_text(uri)

    def _on_tab_changed(self, notebook, page, page_num):
        browser = notebook.get_nth_page(page_num)
        if browser and isinstance(browser, Browser):
            title = browser.get_title() or browser.get_uri() or self.app_name
            window_title = title if self.app_name in title else f"{title} - {self.app_name}"
            self.set_title(window_title)

            uri = browser.get_uri() or ""
            self.url_entry.set_text(uri)

    def present_notification(self, title: str, message: str):
        if NOTIFY_AVAILABLE:
            try:
                icon_arg = self.icon_path if os.path.exists(self.icon_path) else "dialog-information"
                n = Notify.Notification.new(title, message, icon_arg)
                n.show()
            except Exception as e:
                print("Failed displaying desktop notification:", e)

    def _on_key_press(self, widget, event):
        state = event.state & (
            Gdk.ModifierType.CONTROL_MASK
            | Gdk.ModifierType.MOD1_MASK
            | Gdk.ModifierType.SHIFT_MASK
        )
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        alt = bool(state & Gdk.ModifierType.MOD1_MASK)
        keyval = event.keyval

        if ctrl and not alt:
            if keyval in (Gdk.KEY_t, Gdk.KEY_T):
                self.add_tab()
                self._show_url_bar()
                return True
            elif keyval in (Gdk.KEY_w, Gdk.KEY_W):
                cur_browser = self.get_current_browser()
                if cur_browser:
                    self.close_tab_by_widget(cur_browser)
                return True
            elif keyval in (Gdk.KEY_l, Gdk.KEY_L):
                self._show_url_bar()
                return True
            elif keyval in (Gdk.KEY_f, Gdk.KEY_F):
                self.search_bar.focus_entry()
                return True
            elif keyval in (Gdk.KEY_r, Gdk.KEY_R):
                cur_browser = self.get_current_browser()
                if cur_browser:
                    cur_browser.reload()
                return True
        elif alt and not ctrl:
            if keyval == Gdk.KEY_Left:
                cur_browser = self.get_current_browser()
                if cur_browser and cur_browser.can_go_back():
                    cur_browser.go_back()
                return True
            elif keyval == Gdk.KEY_Right:
                cur_browser = self.get_current_browser()
                if cur_browser and cur_browser.can_go_forward():
                    cur_browser.go_forward()
                return True
        elif keyval == Gdk.KEY_Escape:
            if self.search_bar.get_visible():
                self.search_bar._on_close(None)
                return True
            if self.url_box.get_visible():
                self.url_box.hide()
                cur_browser = self.get_current_browser()
                if cur_browser:
                    cur_browser.grab_focus()
                return True

        return False

    def _show_url_bar(self):
        self.url_box.show()
        for child in self.url_box.get_children():
            child.show()
        self.url_entry.grab_focus()
        self.url_entry.select_region(0, -1)

    def _go_to_url(self, entry):
        url = entry.get_text().strip()
        if url:
            if not url.lower().startswith("http://") and not url.lower().startswith("https://"):
                url = "https://" + url
            cur_browser = self.get_current_browser()
            if cur_browser:
                cur_browser.load_uri(url)
                cur_browser.grab_focus()
        self.url_box.hide()

    def restore_window_state(self):
        self.set_default_size(1200, 900)
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r") as f:
                    data = json.load(f)
                width = data.get("width", 1200)
                height = data.get("height", 900)
                x = data.get("x")
                y = data.get("y")
                maximized = data.get("maximized", False)

                self.resize(width, height)
                if x is not None and y is not None:
                    self.move(x, y)
                if maximized:
                    self.maximize()
            except Exception as e:
                print("Failed loading window state:", e)

    def save_window_state(self):
        try:
            window = self.get_window()
            state = window.get_state() if window else 0
            maximized = bool(state & Gdk.WindowState.MAXIMIZED)
            width, height = self.get_size()
            x, y = self.get_position()

            data = {
                "width": width,
                "height": height,
                "x": x,
                "y": y,
                "maximized": maximized,
            }
            with open(self.config_path, "w") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print("Failed saving window state:", e)

    def _on_delete_event(self, widget, event):
        self.save_window_state()
        return False


def main():
    parser = argparse.ArgumentParser(
        prog="spapp-gtk3",
        description="Single Purpose Application (GTK3 Backend) - Web app to desktop container",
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

    GLib.set_prgname(args.desktop_file_name)
    GLib.set_application_name(args.app_name)

    spell_langs = parse_spell_languages(args.spell_languages) if args.enable_spellcheck else None

    app_win = Spapp(
        args.org_name,
        args.app_name,
        args.icon_path,
        args.url,
        open_external=args.open_external,
        enable_spellcheck=args.enable_spellcheck,
        spell_languages=spell_langs,
    )
    app_win.connect("destroy", Gtk.main_quit)
    app_win.show_all()

    Gtk.main()


if __name__ == "__main__":
    main()
