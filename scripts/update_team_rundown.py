"""Generate/check the German team overview from the versioned roster.

Descriptions are reviewed alongside role versions. New/changed roles must be
translated deliberately; no fallback to untranslated names or invented members.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "docs/team-rundown-de.md"

# Stable ID -> (canonical role, reviewed public role version, parent ID,
# German station title, reviewed explanation). Update this mapping when the
# manifest changes, review the description against the public role summaries.
DESCRIPTIONS = {
    "kiwi": (
        "Overseer",
        "1.12.2",
        None,
        "Projektkoordination",
        "Übersetzt unsere Projektideen in konkrete Aufgaben für die Fachrollen, fragt nur bei wichtigen fehlenden Angaben nach, koordiniert und prüft Ergebnisse. "
        "Kiwi ist unser Ansprechpartner, nicht Ersatz für die Fachrollen.",
    ),
    "hotaru": (
        "Hardware & Sensors",
        "1.12.0",
        "kiwi",
        "Elektronik und Sensoren",
        "Prüft die tatsächlichen Bauteile, Messsensoren, sichere Verkabelung und LED-Ampel. "
        "Pflegt die Teileliste: vorhanden, bestellt, noch nötig oder optional. "
        "Wir Menschen verdrahten erst nach Freigabe.",
    ),
    "shigure": (
        "Data & Backend",
        "1.12.0",
        "kiwi",
        "Daten und Programm auf dem Pi",
        "Sammelt getrennte Messwerte, speichert sie in SQLite, berechnet Statistiken und "
        "Lüftungsempfehlungen. Liefert eine einheitliche Datenschnittstelle für die Webseite.",
    ),
    "kohaku": (
        "Dashboard & UX",
        "1.12.0",
        "kiwi",
        "Webseite und Bedienbarkeit",
        "Gestaltet unsere Messwert-Webseite für Handy und PC: Karten, Diagramme, "
        "verständliche Warnungen und Einstellungen. Entwicklungsgrafiken sind separat.",
    ),
    "kazane": (
        "Integrations",
        "1.12.0",
        "kiwi",
        "Wetter, Schulserver und Netzwerk",
        "Verbindet (nach Freigabe) Wetterdaten und die Schul-MQTT-Schnittstelle mit ClassPi. "
        "Prüft lokale Erreichbarkeit und dass Ausfälle die Messung nicht stoppen.",
    ),
    "ritsu": (
        "DevOps & QA",
        "1.12.0",
        "kiwi",
        "Installation und Qualitätsprüfung",
        "Prüft unabhängige Tests, Installation auf dem Pi, Datensicherung, Neustart und "
        "sichere Rückkehr zum vorherigen Stand. Eine Simulation ist kein Hardware-Test.",
    ),
    "koyori": (
        "Requirements & Delivery",
        "1.12.0",
        "kiwi",
        "Anforderungen, Dokumentation und Abgabe",
        "Vergleicht Arbeitsfortschritt mit der Schulaufgabe, pflegt Nachweise, Anleitungen, "
        "Teamübersicht und Vorbereitung unserer Präsentation. KI-Nutzung bleibt dokumentiert.",
    ),
    "takumi": (
        "Mechanical & 3D Design",
        "1.2.0",
        "kiwi",
        "Gehäuse und 3D-Konstruktion",
        "Entwirft editierbare Modelle, Halterungen, Luftführung und Zugänglichkeit. "
        "Maße, Passform, Druck und Kühlung werden separat geprüft. Der Teampartner übernimmt "
        "nach Freigabe den 3D-Druck; Kiwi koordiniert.",
    ),
    "ritsu-chihaya": (
        "Independent browser QA reviewer",
        "1.0.2",
        "ritsu",
        "Unabhängige Browser-Prüfung",
        "Unterstützt Ritsu bei ausdrücklich zugewiesenen Browser-Tests. Eine nicht "
        "verfügbare Testumgebung wird als Hindernis dokumentiert, nicht als bestandener Test.",
    ),
    "fuyune": (
        "Character & production asset artist",
        "1.2.0",
        "kohaku",
        "Figuren und wiederverwendbare Grafikdateien",
        "Erstellt im Auftrag von Kohaku/Kiwi freigegebene Illustrationen zur Entwicklung. Diese Grafiken sind getrennt "
        "von der ClassPi-Messwert-Webseite.",
    ),
    "suzune": (
        "Room concept artist",
        "1.1.0",
        "kohaku",
        "Raum-Grafikkonzepte",
        "Entwirft im Rahmen zugewiesener Konzeptarbeit Räume aus der Draufsicht, mit "
        "passenden Wegen, Möbeln und Zugängen. Kein selbstständiger Umbau des Dashboards.",
    ),
}


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def render(roster: dict, seats: dict) -> str:
    workers = roster["workers"]
    index = {row["id"]: row for row in workers}
    if len(index) != len(workers) or set(index) != set(DESCRIPTIONS):
        missing = sorted(set(index) - set(DESCRIPTIONS))
        extra = sorted(set(DESCRIPTIONS) - set(index))
        raise ValueError(f"German descriptions out of sync: missing={missing}, extra={extra}")

    lines = [
        "# ClassPi – unser Team und die Aufgabenstationen",
        "",
        f"**Rollenstand: v{roster['baseline_version']} · Gruppe 04**",
        "",
        "Diese Übersicht hilft dir, das Schulprojekt zu verstehen. Die Namen stehen für "
        "tatsächlich registrierte KI-Arbeitsrollen mit klaren Zuständigkeiten. Das ist keine "
        "Echtzeitanzeige, keine Aussage, dass alle gleichzeitig arbeiten, und kein Nachweis "
        "fertiger Funktionen. Die Anleitungen und Zuständigkeiten sind in Git versioniert.",
        "",
        "## Wer kümmert sich worum?",
        "",
        "<!-- BEGIN GENERATED ROSTER -->",
        "| Station / Kennung | Zuständigkeit (Deutsch) | Berichtet an | Rollenfassung |",
        "|---|---|---|---|",
    ]
    for row in workers:
        ident = row["id"]
        role, version, parent_id, title, explanation = DESCRIPTIONS[ident]
        if (row["role"], row["role_version"], row["parent_id"]) != (
            role,
            version,
            parent_id,
        ):
            raise ValueError(f"Review German description for changed role: {ident}")
        membership = row["membership"]
        if membership not in {"active", "retired"}:
            raise ValueError(f"Unknown membership for {ident}: {membership}")
        retired = " (ehemalige Rolle)" if membership == "retired" else ""
        parent = index[parent_id]["display_name"] if parent_id else "Projektleitung (Mensch)"
        role_link = f"[{role} · v{version}](../{row['role_file']})"
        lines.append(
            f"| **{row['display_name']}**{retired} (`{ident}`) | **{title}:** {explanation} "
            f"| {parent} | {role_link} |"
        )

    count = sum(row["membership"] == "active" for row in workers)
    lead_count = sum(
        row["parent_id"] == "kiwi" and row["membership"] == "active" for row in workers
    )
    assistant_count = sum(
        row["parent_id"] not in {None, "kiwi"} and row["membership"] == "active" for row in workers
    )
    lines.extend(
        [
            "<!-- END GENERATED ROSTER -->",
            "",
            f"Die Rollenliste umfasst {count} registrierte Teammitglieder "
            f"(Kiwi, {lead_count} Fachleitungen und {assistant_count} zugeordnete "
            "Assistenzrollen). Das sind keine gleichzeitigen Arbeitsplätze oder "
            "laufenden Aufgaben.",
            "",
            "## Geplante Plätze sind keine zusätzlichen Teammitglieder",
            "",
            "Die folgenden Namen sind Ideen für mögliche spätere Verstärkung. Sie sind "
            "**nicht rekrutiert** und können nicht angesprochen oder mit Aufgaben beauftragt "
            "werden. Erst ein tatsächlich eingerichteter, geprüfter Arbeitsauftrag und die "
            "Registrierung würden das ändern.",
            "",
            "<!-- BEGIN GENERATED PLANNED SEATS -->",
        ]
    )
    actual_names = {row["display_name"].casefold() for row in workers}
    planned_names = set()
    for parent_id, plans in seats["departments"].items():
        parent = index.get(parent_id)
        if parent is None or parent["membership"] != "active" or parent["parent_id"] != "kiwi":
            raise ValueError(f"Unknown or inactive department for planned seats: {parent_id}")
        names = [entry["name"] for entry in plans]
        for name in names:
            key = name.casefold()
            if key in actual_names or key in planned_names:
                raise ValueError(f"Planned seat conflicts with worker or another seat: {name}")
            planned_names.add(key)
        lines.append(f"- {parent['display_name']}: {', '.join(names) if names else 'keine'}.")
    lines.extend(
        [
            "<!-- END GENERATED PLANNED SEATS -->",
            "",
            "## So arbeiten die Stationen zusammen",
            "",
            "- **Von der Elektronik zur Webseite:** Hotaru beschreibt geprüfte Sensoren "
            "und Messwertformate. Shigure nimmt die Daten auf, Kohaku zeigt sie an. "
            "Wenn eine Schnittstelle geändert werden soll, prüfen die betroffenen Rollen "
            "die Änderung und bestätigen sie zuerst.",
            "- **Vom 3D-Modell zur Hardware:** Takumi liefert Maße und Modell. Hotaru prüft "
            "die elektrische Sicherheit, Ritsu kontrolliert die Modell-/Testnachweise. "
            "Kiwi koordiniert den Teampartner (3D-Druck) nach geprüfter Drucker-, "
            "Profil- und Filamentwahl sowie Freigabe der Passformprüfung. Der Projektinhaber "
            "misst bzw. prüft bei Bedarf die Passform und übernimmt die elektrische Verkabelung "
            "erst nach Freigabe. Ritsu bewertet tatsächliche Nachweise.",
            "- **Vom Netzwerk zur Abgabe:** Kazane prüft Wetter, MQTT und das lokale Netz. "
            "Ritsu dokumentiert tatsächliche Prüfergebnisse, Koyori gleicht sie mit der "
            "Schulaufgabe ab, und Kiwi entscheidet über die Integration.",
            "",
            "Eine Übergabe ist also nicht einfach „fertig“: Der Empfänger prüft die konkrete "
            "Version und die Nachweise. Was nicht ausgeführt oder bestätigt wurde, bleibt offen. "
            "Die [technischen Verträge](engineering-contracts.md) beschreiben diese Regeln genauer.",
            "",
            "Unsere [Erfahrungen und Lernregeln](lessons-learned.md) halten fest, was bei "
            "tatsächlichen Prüfungen gelang oder scheiterte und was wir beim nächsten Mal "
            "wiederholen oder vermeiden. Simulationen sind kein Hardware-Nachweis.",
            "",
            "## Wie du mithelfen kannst",
            "",
            "- Lies zuerst die [Partner-Übersicht](partner-briefing-de.md) und die "
            "[Installationsanleitung](installation-de.md). Die öffentliche Dokumentation kannst "
            "du direkt lesen.",
            "- Besprich fachliche Fragen und tatsächliche Ergebnisse mit der Projektleitung "
            "über Kiwi. Zum Beispiel: „Kann Ritsu die Installation meines Pi prüfen?“ Die "
            "zuständige Rolle prüft konkrete Nachweise; eine Anfrage allein ist keine Freigabe.",
            "- Persönliche Chats, Passwörter und private Informationen gehören nicht in "
            "öffentliche Projektunterlagen. Interne Zusammenarbeit und Zugänge bleiben separat.",
            "- Verwendet für tatsächliche Funktionen und Tests die "
            "[Anforderungs- und Nachweisliste](requirements-matrix.md); die Zuständigkeit einer "
            "Rolle bedeutet nicht, dass die zugehörige Funktion schon fertig oder physisch "
            "geprüft ist.",
            "",
            "## Wie diese Übersicht aktuell bleibt",
            "",
            "Koyori aktualisiert die Erläuterungen bei geprüften Rollenänderungen. Die Namen, "
            "Kennungen, Rollenfassungen, Zuordnungen und geplanten Plätze werden aus der "
            "[Rollenliste](../agents/manifest.json) und den "
            "[geplanten Plätzen](../agents/planned-seats.json) reproduzierbar übernommen. "
            "Die Übersetzungen werden bei jeder betroffenen Rollenänderung bewusst geprüft; "
            "die Prüfung schlägt fehl, wenn eine Rolle oder Version nicht übersetzt ist.",
            "",
            "```sh",
            "python3 scripts/update_team_rundown.py --write",
            "python3 scripts/update_team_rundown.py --check",
            "python3 scripts/validate_roster.py",
            "```",
            "",
            "Nur aus dem Projektordner ausführen. `--write` erzeugt diese Datei neu, "
            "`--check` prüft sie ohne Änderung. Die Rollenprüfung prüft diese Übersicht "
            "ebenfalls. Bei Änderungen zuerst die geprüften öffentlichen Rollenübersichten und die deutsche "
            "Beschreibung aktualisieren, anschließend erzeugen und prüfen. Kiwi integriert "
            "den geprüften Stand. Keine Echtzeitdaten, privaten Chatverläufe oder Arbeitsstatus "
            "werden daraus abgeleitet.",
        ]
    )
    return "\n".join(lines) + "\n"


def expected_content() -> bytes:
    roster = load_json(ROOT / "agents/manifest.json")
    plans = load_json(ROOT / "agents/planned-seats.json")
    return render(roster, plans).encode("utf-8")


def check() -> None:
    if not TARGET.exists() or TARGET.read_bytes() != expected_content():
        raise ValueError("German team rundown is stale; review translations and regenerate")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="regenerate the Markdown file")
    mode.add_argument("--check", action="store_true", help="verify without editing (default)")
    args = parser.parse_args()
    try:
        if args.write:
            TARGET.write_bytes(expected_content())
        check()
    except (ValueError, KeyError) as exc:
        parser.exit(1, f"Team rundown check failed: {exc}\n")
    print("German team rundown matches manifest, reviewed roles and planned seats.")


if __name__ == "__main__":
    main()
