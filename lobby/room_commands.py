"""The `lobby room ...` commands."""
import re
import socket
import time
from pathlib import Path

from lobby.code_version import run_git
from lobby.room_client import (
    call_room, join_room, leave_room, read_room_settings,
    save_room_settings, settings_path, share_handoff, take_handoff,
)
from lobby.room_server import create_room, create_room_app, new_code
from lobby.shared_handoff import has_unshared_code, make_shared_handoff


def clean_name(name):
    """Keep only what the room accepts in a name."""
    return re.sub(r"[^\w .-]", "", name).strip()[:30] or "Guest"


def choose_name(project, name):
    return clean_name(name or run_git(project, "config", "user.name") or "")


def find_my_address():
    """Find this computer's address on the Wi-Fi. This sends nothing."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as connection:
        try:
            connection.connect(("10.255.255.255", 1))
            return connection.getsockname()[0]
        except OSError:  # no network
            return "127.0.0.1"


def prepare_room(project, name, port):
    """Make the room, or open yesterday's room again with a new code."""
    database = Path(project) / ".lobby" / "room.db"
    address = f"http://127.0.0.1:{port}"

    if database.exists() and settings_path(project).exists():
        settings = read_room_settings(project)
        if "127.0.0.1" in settings["address"]:
            save_room_settings(project, address, settings["key"], settings["name"])
            return new_code(database)

    if settings_path(project).exists():
        raise ValueError("This project is already in someone's room. To host your own, first run: lobby room leave")

    database.unlink(missing_ok=True)
    code, host_key = create_room(database, name)
    save_room_settings(project, address, host_key, name)
    return code


def run_create(project, options):
    import uvicorn

    code = prepare_room(project, choose_name(project, options.name), options.port)
    print("Your room is open. Send this to your friend:\n")
    print(f"  lobby room join http://{find_my_address()}:{options.port}/{code}\n")
    print("They need their own copy of this Git project, with Lobby turned on.")
    print("They will tell you a 4-digit number. Approve them in another terminal, or in lobby open:\n")
    print("  lobby room approve <number>\n")
    print("Use a Wi-Fi network you trust, because messages aren't encrypted yet.")
    print("Keep this window open. Press Ctrl+C to close the room.")

    app = create_room_app(Path(project) / ".lobby" / "room.db")
    # 0.0.0.0 lets other computers on the same Wi-Fi connect.
    uvicorn.run(app, host="0.0.0.0", port=options.port, log_level="warning")


def run_join(project, options):
    def show_number(number):
        print(f"\nTell the host this number: {number}\nWaiting for them to approve you...", flush=True)

    if settings_path(project).exists():
        raise ValueError("You are already in a room. To join another one, first run: lobby room leave")
    join_room(project, options.link, choose_name(project, options.name), show_number)
    print("\nYou're in! Run lobby open and keep it running to see the room.")


def run_approve(project, options):
    person = call_room(project, "POST", "/approve", {"number": options.number})
    print(f"{person['name']} is now in the room.")


def run_remove(project, options):
    person = call_room(project, "POST", "/remove", {"name": options.name})
    print(f"{person['name']} no longer has access. Anything they already copied stays with them.")


def run_list(project, options):
    room = call_room(project, "GET", "/room")
    print("In the room:", ", ".join(member["name"] for member in room["members"]))
    for person in room["requests"]:
        print(f"Waiting: {person['name']} (number {person['number']})")
    if not room["handoffs"]:
        print("No handoffs yet. Share yours with: lobby room share")
    for handoff in room["handoffs"]:
        when = time.strftime("%d %b %H:%M", time.localtime(handoff["time"]))
        print(f"#{handoff['id']}  {handoff['from']}, {when}, branch {handoff['branch']}: {handoff['goal'][:80]}")


def run_share(project, options):
    read_room_settings(project)  # stop early if we aren't in a room
    print(make_shared_handoff(project)["text"])
    if has_unshared_code(project):
        print("Note: some of your code isn't on GitHub yet. Your friend will need it, so commit and push it.\n")
    if input("Share this with everyone in the room? (y/n) ").strip().lower() != "y":
        print("Nothing was shared.")
        return
    print(f"Shared as handoff #{share_handoff(project)}.")


def run_take(project, options):
    print(take_handoff(project, options.handoff))
    if not options.no_open:
        from lobby.cli import open_agent

        return open_agent(project, options.agent)


def run_leave(project, options):
    leave_room(project)
    print("You left the room. Your own record is still here.")


ACTIONS = {
    "create": run_create,
    "join": run_join,
    "approve": run_approve,
    "remove": run_remove,
    "list": run_list,
    "share": run_share,
    "take": run_take,
    "leave": run_leave,
}
