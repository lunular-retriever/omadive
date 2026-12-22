"""Scoped AT-SPI change hints. A hint always needs a fresh observation."""

from jeepney import DBusAddress, HeaderFields, MessageType, new_method_call
from jeepney.bus_messages import message_bus
from jeepney.io.blocking import open_dbus_connection
from localdive.a11y.atspi import _bus_address

EVENTS = ("object:children-changed", "object:visible-data-changed", "object:property-change:accessible-name",
          "object:state-changed:checked", "object:state-changed:selected",
          "object:state-changed:expanded", "object:state-changed:showing")


def watch(pid, stop, changed):
    registry = DBusAddress("/org/a11y/atspi/registry", "org.a11y.atspi.Registry", "org.a11y.atspi.Registry")
    try:
        with open_dbus_connection(_bus_address()) as connection:
            owners = {}
            connection.send_and_get_reply(message_bus.AddMatch(
                "type='signal',interface='org.a11y.atspi.Event.Object'"), timeout=.5)
            for event in EVENTS:
                if stop.is_set():
                    return
                reply = connection.send_and_get_reply(new_method_call(
                    registry, "RegisterEvent", "sass", (event, [], "")), timeout=.5)
                if reply.header.message_type != MessageType.method_return:
                    return
            while not stop.is_set():
                try:
                    signal = connection.receive(timeout=.2)
                except TimeoutError:
                    continue
                fields = signal.header.fields
                if fields.get(HeaderFields.interface) != "org.a11y.atspi.Event.Object":
                    continue
                member = fields.get(HeaderFields.member)
                detail = signal.body[0] if signal.body else ""
                if (member == "StateChanged" and detail not in {"checked", "selected", "expanded", "showing"}
                        or member == "PropertyChange" and detail != "accessible-name"
                        or member not in {"StateChanged", "PropertyChange", "ChildrenChanged", "VisibleDataChanged"}):
                    continue
                sender = fields.get(HeaderFields.sender)
                if not sender:
                    continue
                if sender not in owners:
                    reply = connection.send_and_get_reply(message_bus.GetConnectionUnixProcessID(sender), timeout=.4)
                    if len(owners) >= 32:
                        owners.clear()
                    owners[sender] = reply.body[0] if reply.header.message_type == MessageType.method_return else None
                if owners[sender] == pid and not stop.is_set():
                    changed()
    except (OSError, EOFError, RuntimeError, ValueError):
        # A compositor event or local pixel sample can still wake the guide.
        return
