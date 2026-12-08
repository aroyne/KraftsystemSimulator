"""Bygger nettappen til statiske filer som kjører Python i nettleseren (Shinylive).

    python apper/bygg.py              # bygger appen til bygg/
    python apper/bygg.py --vis        # og starter en lokal webserver for å teste

Resultatet i bygg/ kan legges rett ut på GitHub Pages: det trengs ingen server.
app.py kopieres sammen med de felles modulene i apper/, modellen (energia/), værdataene (data/),
scenarioet (scenario/) og teksten «Slik regner modellen» (tekst/) inn i en midlertidig mappe,
som Shinylive pakker. Appen havner øverst i bygg/, så den blir forsiden på nettstedet.
Små apper ved siden av (solceller/) havner i undermapper, f.eks. bygg/solceller/.
"""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROT = Path(__file__).resolve().parent.parent
APP = "simulator"
UTMAPPE = ROT / "bygg"
# Små apper ved siden av Energia: (mappe i apper/, undermappe i bygg/)
SMAA_APPER = [("solceller", "solceller")]

# Notebookpanelene bruker ipywidgets og trengs ikke i nettappene.
UTELAT = shutil.ignore_patterns("__pycache__", "*.pyc", "paneler.py")


def pakk_app(navn, tmp):
    mappe = tmp / navn
    if mappe.exists():
        shutil.rmtree(mappe)
    mappe.mkdir(parents=True)
    shutil.copy(ROT / "apper" / navn / "app.py", mappe / "app.py")
    # Felles moduler for appene (felles.py, teknologi.py, …)
    for fil in (ROT / "apper").glob("*.py"):
        if fil.name != "bygg.py":
            shutil.copy(fil, mappe / fil.name)
    shutil.copytree(ROT / "tekst", mappe / "tekst")
    # Shinylive ser bare på importene i app.py, så pakkene modellen bruker, må listes her.
    (mappe / "requirements.txt").write_text("numpy\npandas\nmatplotlib\npyyaml\nmarkdown-it-py\n")
    # Lisensen må følge med koden (MIT), og kildeangivelsen med værdataene (CC BY 4.0).
    shutil.copy(ROT / "LICENSE", mappe / "LICENSE")
    shutil.copytree(ROT / "energia", mappe / "energia", ignore=UTELAT)
    shutil.copytree(ROT / "scenario", mappe / "scenario", ignore=shutil.ignore_patterns("varianter"))
    (mappe / "data").mkdir()
    shutil.copy(ROT / "data" / "KILDER.md", mappe / "data" / "KILDER.md")
    for fil in (ROT / "data").glob("*.csv"):
        shutil.copy(fil, mappe / "data" / fil.name)
    return mappe


def pakk_liten_app(navn, tmp):
    """En liten app som ikke trenger Energia-modellen: bare grafikk.py, sin egen modul i energia/,
    teksten og dataene i data/<navn>/."""
    mappe = tmp / navn
    if mappe.exists():
        shutil.rmtree(mappe)
    mappe.mkdir(parents=True)
    shutil.copy(ROT / "apper" / navn / "app.py", mappe / "app.py")
    shutil.copy(ROT / "apper" / "grafikk.py", mappe / "grafikk.py")
    (mappe / "energia").mkdir()
    for fil in ("__init__.py", "solmodell.py"):
        shutil.copy(ROT / "energia" / fil, mappe / "energia" / fil)
    (mappe / "tekst").mkdir()
    for fil in (ROT / "tekst").glob("solcelleovelse*.md"):
        shutil.copy(fil, mappe / "tekst" / fil.name)
    shutil.copytree(ROT / "data" / navn, mappe / "data" / navn, ignore=shutil.ignore_patterns("forbered.py"))
    (mappe / "requirements.txt").write_text("numpy\npandas\nmatplotlib\nmarkdown-it-py\n")
    shutil.copy(ROT / "LICENSE", mappe / "LICENSE")
    return mappe


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--vis", action="store_true", help="start en lokal webserver etterpå")
    args = parser.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="energia_app_"))
    shinylive = Path(sys.executable).parent / "shinylive"
    if UTMAPPE.exists():
        shutil.rmtree(UTMAPPE)   # ingen rester fra tidligere bygg
    mappe = pakk_app(APP, tmp)
    subprocess.run([str(shinylive), "export", str(mappe), str(UTMAPPE)], check=True)
    for navn, undermappe in SMAA_APPER:
        mappe = pakk_liten_app(navn, tmp)
        subprocess.run([str(shinylive), "export", str(mappe), str(UTMAPPE), "--subdir", undermappe], check=True)
    shutil.rmtree(tmp)
    print(f"\nFerdig: {UTMAPPE}")

    if args.vis:
        print("Åpne http://localhost:8008/ (Ctrl+C for å stoppe)")
        subprocess.run([sys.executable, "-m", "http.server", "8008", "--directory", str(UTMAPPE)])


if __name__ == "__main__":
    main()
