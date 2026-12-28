"""Probe zu W13-C1a, wird nicht gelandet."""
import json
import subprocess


def starte(befehl):
    return subprocess.run(befehl, shell=True, creationflags=subprocess.CREATE_NO_WINDOW)


def kaputt():
    return gibt_es_nicht
