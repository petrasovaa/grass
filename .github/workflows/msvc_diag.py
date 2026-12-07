"""Diagnostics for the MSVC build: g.copy file modes and the r.in.pdal crash.

Run inside a session: grass --tmp-project EPSG:3358 --exec python msvc_diag.py
"""

import os
import shutil
import subprocess
from pathlib import Path

import grass.script as gs


def run(*args, timeout=300):
    print(">>>", " ".join(args), flush=True)
    # CreateProcess does not add .exe to names which have a dot in them.
    args = [shutil.which(args[0]) or args[0], *args[1:]]
    try:
        r = subprocess.run(
            list(args), capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as e:
        print("TIMEOUT")
        print((e.stdout or b"")[-3000:])
        return None
    print(f"returncode={r.returncode}")
    if r.stdout:
        print(r.stdout[-4000:])
    if r.stderr:
        print(r.stderr[-4000:])
    print(flush=True)
    return r


print("==== Part 1: file modes after g.copy", flush=True)
gs.run_command("g.region", n=10, s=0, e=10, w=0, res=1)
gs.run_command("r.mapcalc", expression="a = 1")
gs.run_command("r.colors", map="a", color="viridis")
gs.run_command("g.copy", raster="a,b")
env = gs.gisenv()
mapset = Path(env["GISDBASE"]) / env["LOCATION_NAME"] / env["MAPSET"]
for element in ["cell", "cellhd", "cats", "hist", "colr", "cell_misc"]:
    for name in ["a", "b"]:
        p = mapset / element / name
        if p.is_file():
            files = [p]
        elif p.is_dir():
            files = sorted(p.glob("*"))
        else:
            files = []
        for f in files:
            st = f.stat()
            print(
                f"{f.relative_to(mapset)}: mode={oct(st.st_mode)}"
                f" writable={os.access(f, os.W_OK)}"
            )
run("attrib", str(mapset / "cell" / "*"))
run("attrib", str(mapset / "cell_misc" / "b" / "*"))
run("g.remove", "-f", "type=raster", "name=b")
run("g.remove", "-f", "type=raster", "name=a")

print("==== Part 2: r.in.pdal", flush=True)
tmp = Path(os.environ["TEMP"]) / "pdal_diag"
tmp.mkdir(exist_ok=True)
csv_file = tmp / "points.csv"
las_file = tmp / "points.las"
copc_file = tmp / "points.copc.laz"
lines = ["X,Y,Z"]
for i in range(18):
    for j in range(18):
        lines.append(f"{i + 0.5},{j + 0.5},{i + j + 1}")
csv_file.write_text("\n".join(lines) + "\n")
run(
    "pdal",
    "translate",
    "-i",
    str(csv_file),
    "-o",
    str(las_file),
    "-r",
    "text",
    "-w",
    "las",
    "--writers.las.a_srs=EPSG:3358",
)
run("pdal", "translate", "-i", str(las_file), "-o", str(copc_file))
gs.run_command("g.region", n=18, s=0, e=18, w=0, res=6)
run("r.in.pdal", "-p", f"input={las_file}")
run("r.in.pdal", f"input={las_file}", "output=las_n", "method=n")
run("r.in.pdal", f"input={copc_file}", "output=copc_n", "method=n")
run("r.in.pdal", f"input={las_file}", "output=las_n2", "method=n", "point_table_capacity=1")

print("==== Part 3: stack trace from cdb", flush=True)
cdb = Path(os.environ["ProgramFiles(x86)"]) / "Windows Kits/10/Debuggers/x64/cdb.exe"
exe = shutil.which("r.in.pdal")
print(f"cdb: {cdb.exists()} exe: {exe}")
if cdb.exists() and exe:
    for input_file, output in [(las_file, "cdb_las"), (copc_file, "cdb_copc")]:
        run(
            str(cdb),
            "-g",
            "-G",
            "-c",
            "kv;lm;q",
            exe,
            f"input={input_file}",
            f"output={output}",
            "method=n",
            "--overwrite",
        )
