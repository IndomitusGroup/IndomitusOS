# Guardroom's Firewall page: which programs other devices may reach, and from
# which networks. Changes go through indomitusos-firewall, which asks for a
# password.
# SPDX-License-Identifier: GPL-3.0-or-later
import gettext
import re
import subprocess
import threading
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk, Pango  # noqa: E402

import checks  # noqa: E402

_ = gettext.gettext
HELPER = "/usr/libexec/indomitusos-firewall"
OFF_HELPER = "/usr/libexec/indomitusos-firewall-off"
OFF_FOR = (("15", _("For 15 minutes")), ("60", _("For an hour")), ("restart", _("Until the computer restarts")),
           ("stay", _("Until I turn it on again")))
PLACES = (("closed", _("Closed")), ("home", _("On my home network")), ("everywhere", _("Everywhere")))
# What people connect to, not what a VPN or a virtual machine makes
KINDS = {"802-3-ethernet": "network-wired-symbolic", "802-11-wireless": "network-wireless-symbolic",
         "gsm": "network-cellular-signal-good-symbolic", "bluetooth": "bluetooth-symbolic"}


def networks():
    """[(uuid, name, icon, zone)] of the networks that are connected now"""
    code, out = checks.run("nmcli", "--terse", "--fields", "UUID,TYPE,NAME", "connection", "show", "--active")
    found = []
    for line in out.splitlines() if code == 0 else []:
        uuid, kind, name = (line.split(":", 2) + ["", ""])[:3]
        if kind in KINDS:
            zone = checks.run("nmcli", "--get-values", "connection.zone", "connection", "show", "uuid", uuid)[1].strip()
            found.append((uuid, re.sub(r"\\(.)", r"\1", name), KINDS[kind], zone))
    return found


def look():
    """Everything the page shows. Takes a moment, so not in the window's thread."""
    return checks.firewall_status(), networks()


def text(words, dim=False, bold=False, big=False):
    label = Gtk.Label(xalign=0, wrap=True, max_width_chars=60)
    label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    label.set_text(words)
    if bold:
        label.set_markup(f"<b>{GLib.markup_escape_text(words)}</b>")
    for name, on in (("dim-label", dim), ("guard-title", big)):
        if on:
            label.get_style_context().add_class(name)
    return label


class Page(Gtk.ScrolledWindow):
    """changed() is called after something was changed, tell(title, text) to
    explain that it wasn't."""

    def __init__(self, changed, tell):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.changed, self.tell, self.busy, self.timer, self.expected = changed, tell, False, 0, False
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.box.set_border_width(24)
        self.add(self.box)
        self.shown, self.again, self.wait = None, False, 0
        monitor = Gio.NetworkMonitor.get_default()
        watching = monitor.connect("network-changed", self.on_network)
        self.connect("destroy", lambda _w: monitor.disconnect(watching))
        self.refresh()

    def refresh(self):
        def work():
            found = look()
            GLib.idle_add(lambda: self.show_state(*found) and False)
        threading.Thread(target=work, daemon=True).start()

    def on_network(self, _monitor, _there):
        """The page is about the networks that are connected now. This comes
        several times when one changes, so wait until it's quiet."""
        if self.wait:
            GLib.source_remove(self.wait)

        def quiet():
            self.wait = 0
            self.refresh()
            return False
        self.wait = GLib.timeout_add_seconds(2, quiet)

    # -- Showing ------------------------------------------------------------
    def show_state(self, status, connected):
        if self.busy:       # it's refreshed again afterwards
            return
        if status and status["on"] and self.shown == (status, connected) and not self.again:
            return          # leaves an open list or the keyboard's place alone
        self.shown, self.again = (status, connected), False
        position = self.get_vadjustment().get_value()
        for child in self.box.get_children():
            child.destroy()
        on = bool(status and status["on"])
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if status is None:          # such as while it's starting
            self.timer = GLib.timeout_add_seconds(3, self.look_again)
        elif not on and status["back"]:
            self.expected = True
            self.timer = GLib.timeout_add_seconds(max(int(status["back"] - time.time()), 0) + 3, self.look_again)
        elif self.expected:         # it came back by itself, or didn't
            self.expected = False
            self.changed()
        self.box.pack_start(self.heading(status), False, False, 0)
        if on:
            opened = checks.openings(status)
            self.section(_("Your networks"), _("The firewall remembers this for each network and switches by itself when you "
                                               "change networks. What's open at home is closed everywhere else.") + " "
                         + self.home_is())
            if connected:
                self.rows(self.network(*n, status) for n in connected)
            else:
                self.box.pack_start(text(_("No network is connected."), dim=True), False, False, 0)
            self.section(_("What other devices can reach"), _("This computer can always reach others. This is about others "
                                                             "reaching it, and you rarely need it."))
            if "home" in opened.values() and not any(self.is_home(n[3], status) for n in connected):
                self.box.pack_start(text(_("You aren't on a home network now, so what's open there is closed at the moment."),
                                         dim=True), False, False, 0)
            others = sorted((w for w in opened if w not in checks.SERVICES), key=lambda w: checks.called(w).casefold())
            self.rows([self.opening(w, *checks.SERVICES[w], opened) for w in checks.SERVICES]
                      + [self.opening(w, checks.called(w)[0].upper() + checks.called(w)[1:], _("Opened by you, or by a program "
                                                                                              "with administrator rights."), opened)
                         for w in others])
            more = Gtk.Button(label=_("Open a port…"), halign=Gtk.Align.START)
            more.connect("clicked", self.on_port)
            self.box.pack_start(more, False, False, 0)
        self.box.show_all()
        GLib.idle_add(lambda: self.get_vadjustment().set_value(position) and False)

    def look_again(self):
        self.timer = 0
        self.refresh()
        return False

    def heading(self, status):
        line = Gtk.Box(spacing=16)
        if status is None:
            icon, style, title, about = ("dialog-question-symbolic", "guard-quiet", _("Couldn't find out whether the firewall is on"),
                                         _("Try again in a moment."))
        elif not status["on"]:
            icon, style, title, about = ("dialog-warning-symbolic", "guard-look", _("The firewall is off"),
                                         _("Other devices on your network can reach every program that's listening.")
                                         + " " + checks.comes_back(status))
        elif checks.lets_all_in(status):
            icon, style, title, about = ("dialog-warning-symbolic", "guard-look", _("The firewall lets everything in"),
                                         _("A network uses a setting (zone) that blocks nothing: {}.").format(
                                             checks.listed(checks.lets_all_in(status))))
        else:
            icon, style, title = "object-select-symbolic", "guard-good", _("The firewall is on")
            about = (_("Other devices can only reach what you've opened here.") if checks.openings(status) else
                     _("Other devices can't reach anything on this computer."))
        image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.DIALOG)
        image.get_style_context().add_class(style)
        line.pack_start(image, False, False, 0)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER)
        words.pack_start(text(title, big=True), False, False, 0)
        words.pack_start(text(about, dim=True), False, False, 0)
        line.pack_start(words, True, True, 0)
        if status:
            switch = Gtk.Switch(active=status["on"], valign=Gtk.Align.CENTER)
            switch.get_accessible().set_name(_("Firewall"))
            switch.connect("notify::active", self.on_switch, status["on"])
            line.pack_end(switch, False, False, 0)
        return line

    def section(self, title, about):
        head = text(title, bold=True)
        head.set_margin_top(10)
        self.box.pack_start(head, False, False, 0)
        self.box.pack_start(text(about, dim=True), False, False, 0)

    def rows(self, rows):
        listed = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        listed.get_style_context().add_class("frame")
        for row in rows:
            listed.add(row)
        self.box.pack_start(listed, False, False, 0)

    def row(self, title, about, choices, now, choose, icon=None):
        line = Gtk.Box(spacing=14)
        line.set_border_width(12)
        if icon:
            line.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR), False, False, 0)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER)
        words.pack_start(text(title, bold=True), False, False, 0)
        if about:
            words.pack_start(text(about, dim=True), False, False, 0)
        line.pack_start(words, True, True, 0)
        choice = Gtk.ComboBoxText(valign=Gtk.Align.CENTER)
        for key, name in choices:
            choice.append(key, name)
        choice.set_active_id(now)
        choice.get_accessible().set_name(title)
        choice.connect("changed", lambda c: choose(c.get_active_id()))
        line.pack_end(choice, False, False, 0)
        row = Gtk.ListBoxRow(activatable=False)
        row.add(line)
        row.choice = choice
        return row

    @staticmethod
    def home_is():
        return _("Mark a network as home only if you trust everyone who's on it. A café, a hotel or a school isn't one.")

    @staticmethod
    def is_home(zone, status):
        return (zone or status["default"]) == checks.HOME_ZONE

    def network(self, uuid, name, icon, zone, status):
        choices = [("home", _("Home network")), ("other", _("Other network"))]
        now = "home" if self.is_home(zone, status) else "other"
        if zone and zone not in (checks.HOME_ZONE, status["default"]):
            now = zone          # set some other way, such as with firewall-cmd
            choices.append((zone, _("Zone: {}").format(zone)))
        return self.row(name, "", choices, now, lambda to: to == now or self.change("network", uuid, to), icon)

    def opening(self, what, title, about, opened):
        now = opened.get(what, "closed")
        choices = list(PLACES)
        if now not in dict(PLACES):
            choices.append((now, _("Zone: {}").format(now)))
        return self.row(title, about, choices, now, lambda to: to == now or self.open(what, title, to))

    # -- Changing -----------------------------------------------------------
    def open(self, what, title, where):
        """Opening something at home does nothing until a network is marked as
        home, so ask about the one that's connected."""
        status, connected = self.shown
        at_home = any(self.is_home(n[3], status) for n in connected)
        connected = [n for n in connected if n[3] in ("", status["default"])]
        if where != "home" or at_home or not connected:
            self.change("open", what, where)
            return
        dialog = Gtk.Dialog(title=_("Are you on your home network?"), transient_for=self.get_toplevel(), modal=True,
                            use_header_bar=False, resizable=False)
        dialog.add_button(_("Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(_("No, I'm somewhere else"), Gtk.ResponseType.NO)
        yes = dialog.add_button(_("Yes, this is home"), Gtk.ResponseType.YES)
        yes.get_style_context().add_class("suggested-action")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(18)
        marks = {}
        about = _("This will only be open on home networks: {}.").format(title) + " "
        if len(connected) == 1:
            about += _("You're connected to {}, which isn't marked as one yet. "
                       "Is it your home network?").format(connected[0][1])
        else:
            about += _("None of the networks you're connected to is marked as one yet. Which of them is home?")
        box.pack_start(text(about), False, False, 0)
        if len(connected) > 1:
            yes.set_sensitive(False)
            for uuid, name, *_rest in connected:
                marks[uuid] = Gtk.CheckButton(label=name)
                marks[uuid].connect("toggled", lambda _b: yes.set_sensitive(any(m.get_active() for m in marks.values())))
                box.pack_start(marks[uuid], False, False, 0)
        box.pack_start(text(self.home_is(), dim=True), False, False, 0)
        dialog.get_content_area().add(box)
        dialog.set_focus(yes)
        dialog.show_all()

        def answered(_dialog, answer):
            homes = [n[0] for n in connected if n[0] not in marks or marks[n[0]].get_active()]
            dialog.destroy()
            if answer in (Gtk.ResponseType.YES, Gtk.ResponseType.NO):
                self.change("open", what, "home", *(homes if answer == Gtk.ResponseType.YES else []))
            else:
                self.again = True       # the list says what was chosen, not what's true
                self.refresh()
        dialog.connect("response", answered)

    def on_switch(self, switch, _property, now):
        if switch.get_active() == now:
            return
        if not now:
            self.change("on")
            return
        dialog = Gtk.Dialog(title=_("Turn the firewall off?"), transient_for=self.get_toplevel(), modal=True,
                            use_header_bar=True, resizable=False)
        dialog.add_button(_("Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(_("Turn off"), Gtk.ResponseType.OK).get_style_context().add_class("destructive-action")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(18)
        box.pack_start(text(_("This helps to find out whether the firewall is what's in the way. While it's off, other "
                              "devices on your network can reach every program that's listening.")), False, False, 0)
        choices, first = {}, None
        for key, name in OFF_FOR:
            choices[key] = Gtk.RadioButton.new_with_label_from_widget(first, name)
            first = first or choices[key]
            box.pack_start(choices[key], False, False, 0)
        box.pack_start(text(_("If that solves it, turn the firewall on again and open what the program needs on this page."),
                            dim=True), False, False, 0)
        dialog.get_content_area().add(box)
        dialog.show_all()
        first.grab_focus()

        def answered(_dialog, answer):
            how = next(key for key, choice in choices.items() if choice.get_active())
            dialog.destroy()
            if answer == Gtk.ResponseType.OK:
                self.change(how, helper=OFF_HELPER)
            else:
                switch.set_active(now)
        dialog.connect("response", answered)

    def change(self, *args, helper=HELPER):
        """Run the helper. The page shows what's true afterwards, whether or
        not the password was given."""
        if self.busy:
            return
        self.busy = True
        self.box.set_sensitive(False)

        def work():
            p = subprocess.run(["pkexec", helper, *args], capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)
            GLib.idle_add(done, p.returncode, p.stderr.strip())

        def done(code, said):
            self.busy, self.again = False, True
            self.box.set_sensitive(True)
            if code not in (0, 126):        # 126: the password question was closed
                self.tell(_("The firewall wasn't changed"), said.splitlines()[-1] if said else "")
            self.refresh()
            self.changed()
            return False
        threading.Thread(target=work, daemon=True).start()

    def on_port(self, _button):
        dialog = Gtk.Dialog(title=_("Open a port"), transient_for=self.get_toplevel(), modal=True, use_header_bar=True,
                            resizable=False)
        dialog.add_button(_("Cancel"), Gtk.ResponseType.CANCEL)
        ok = dialog.add_button(_("Open"), Gtk.ResponseType.OK)
        ok.get_style_context().add_class("suggested-action")
        dialog.set_default_response(Gtk.ResponseType.OK)
        grid = Gtk.Grid(row_spacing=10, column_spacing=12)
        grid.set_border_width(18)
        grid.attach(text(_("For a program or game that tells you which port it needs.")), 0, 0, 2, 1)
        port = Gtk.Entry(activates_default=True, placeholder_text=_("8080, or 6000-6010"))
        protocol, place = Gtk.ComboBoxText(), Gtk.ComboBoxText()
        for key, name in (("tcp", "TCP"), ("udp", "UDP")):
            protocol.append(key, name)
        for key, name in PLACES[1:]:
            place.append(key, name)
        protocol.set_active_id("tcp")
        place.set_active_id("home")
        for i, (name, widget) in enumerate(((_("Port"), port), (_("Type"), protocol), (_("Where"), place)), 1):
            grid.attach(text(name), 0, i, 1, 1)
            grid.attach(widget, 1, i, 1, 1)
            widget.set_hexpand(True)

        def number():
            found = re.fullmatch(r"\s*(\d{1,5})(?:\s*-\s*(\d{1,5}))?\s*", port.get_text())
            if found and 1 <= int(found[1]) <= int(found[2] or found[1]) <= 65535:
                return found[1] + (f"-{found[2]}" if found[2] else "")
            return None
        port.connect("changed", lambda _e: ok.set_sensitive(bool(number())))
        ok.set_sensitive(False)
        dialog.get_content_area().add(grid)
        dialog.show_all()

        def answered(_dialog, answer):
            what = f"{number()}/{protocol.get_active_id()}"
            where = place.get_active_id()
            dialog.destroy()
            if answer == Gtk.ResponseType.OK:
                self.open(what, checks.called(what), where)
        dialog.connect("response", answered)
