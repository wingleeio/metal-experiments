"""Build the original callback and immediate input routes from one motion source."""

from pathlib import Path
from tempfile import TemporaryDirectory
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine import addon
from engine.ring import package as ring
from surface.arrival.admission import schedule
from surface.arrival.phase import cover
from engine.finish.build import replace

HERE = Path(__file__).resolve().parent
ARMS = "FRIL"


def trajectory(base, original):
    points, tapes, earlier = ring.trajectory(base, original)
    host = addon.host(
        HERE.name,
        ARMS,
        """        if arm in "RIL":
            assert info["fractional"] == info["whole"] == 0
        if arm in "IL":
            assert meta["checks"]["R"]["sha256"] == info["sha256"]
""",
    )
    host = replace(host, 'Path(name + ".tape")', '(Path("contact")/(name+".tape"))')
    host = replace(
        host,
        "    return dict(arm=k, width=int(w), height=int(h), storage=int(b))",
        """    layout = dict(arm=k, width=int(w), height=int(h), storage=int(b))
    if k in "RIL":
        (info,) = re.findall(r"^ring (\\d+) (\\d+) (\\d+) (\\d+) (\\d+) (\\d+) (\\d+)$",e.decode(),re.M)
        layout.update(zip(("buffers","pixels","runs","index_bytes","solids","batches","buffer_bytes"),map(int,info)))
    return layout""",
    )
    host = replace(
        host,
        '    meta["meter"] = sha(power)\n    save()',
        """    meta["meter"] = sha(power)
    save()
    if mode == "time":
        from stalls import record
        record(folder,meta,tapes["normal"],call,sha,save)""",
    )
    files = addon.files(
        HERE,
        (
            "PLAN.md",
            "Contact.h",
            "stalls.py",
            "client.patch",
        ),
        host,
    )
    for f, data in earlier.items():
        name = Path(f).name
        k = "contact/" + name
        if k in files or name in ("CHOICE.md", "KERNEL.md"):
            continue
        if name == "Run.command":
            data = (
                data.decode()
                .replace("-Iring ", "-Icontact ")
                .replace("ring/", "contact/")
                .replace("=ring\n", "=contact\n")
                .replace("build/ring", "build/contact")
                .replace("RING.sha256", "CONTACT.sha256")
                .encode()
            )
        if name == "viewport.patch":
            data = replace(
                data.decode(), "arm == 'S' || arm == 'R' || arm == 'D'", "arm != 'F'"
            ).encode()
        if name == "Adapter.h":
            data = replace(
                data.decode(), "arm == 'R' || arm == 'D'", "arm == 'R' || arm == 'I' || arm == 'L'"
            ).encode()
        files[k] = data
    return points, tapes, files


def files():
    with TemporaryDirectory() as temp:
        base = Path(temp) / "base"
        _, original = schedule.tape(cover.compile_owner(base, "G"))
        return trajectory(base, original)[2]


if __name__ == "__main__":
    addon.cli(HERE, files)
