"""Bygger nettappene til statiske filer som kjører Python i nettleseren (Shinylive).

    python apper/bygg.py              # bygger alle appene til bygg/apper/
    python apper/bygg.py --vis        # og starter en lokal webserver for å teste

Resultatet i bygg/ kan legges rett ut på GitHub Pages: det trengs ingen server.
For hver app kopieres app.py sammen med modellen (energia/), værdataene (data/)
og scenarioet (scenario/) inn i en midlertidig mappe, som Shinylive pakker.
"""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent
APPER = ["okt1"]
UTMAPPE = ROT / "bygg"

# Notebookpanelene bruker ipywidgets og trengs ikke i nettappene.
UTELAT = shutil.ignore_patterns("__pycache__", "*.pyc", "paneler.py")


def pakk_app(navn, tmp):
    mappe = tmp / navn
    if mappe.exists():
        shutil.rmtree(mappe)
    mappe.mkdir(parents=True)
    shutil.copy(ROT / "apper" / navn / "app.py", mappe / "app.py")
    # Shinylive ser bare på importene i app.py, så pakkene modellen bruker, må listes her.
    (mappe / "requirements.txt").write_text("numpy\npandas\nmatplotlib\npyyaml\n")
    # Lisensen må følge med koden (MIT), og kildeangivelsen med værdataene (CC BY 4.0).
    shutil.copy(ROT / "LICENSE", mappe / "LICENSE")
    shutil.copytree(ROT / "energia", mappe / "energia", ignore=UTELAT)
    shutil.copytree(ROT / "scenario", mappe / "scenario", ignore=shutil.ignore_patterns("varianter"))
    (mappe / "data").mkdir()
    shutil.copy(ROT / "data" / "KILDER.md", mappe / "data" / "KILDER.md")
    for fil in (ROT / "data").glob("*.csv"):
        shutil.copy(fil, mappe / "data" / fil.name)
    return mappe


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--vis", action="store_true", help="start en lokal webserver etterpå")
    args = parser.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="energia_apper_"))
    shinylive = Path(sys.executable).parent / "shinylive"
    (UTMAPPE / "apper").mkdir(parents=True, exist_ok=True)
    for navn in APPER:
        mappe = pakk_app(navn, tmp)
        # Alle appene deler Shinylive-filene i bygg/shinylive/; hver app får sin egen undermappe.
        subprocess.run([str(shinylive), "export", str(mappe), str(UTMAPPE), "--subdir", f"apper/{navn}"],
                       check=True)
    shutil.rmtree(tmp)
    print(f"\nFerdig: {UTMAPPE / 'apper'}")

    if args.vis:
        print("Åpne http://localhost:8008/apper/okt1/ (Ctrl+C for å stoppe)")
        subprocess.run([sys.executable, "-m", "http.server", "8008", "--directory", str(UTMAPPE)])


if __name__ == "__main__":
    main()
