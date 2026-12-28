"""Valeurs de départ d'un programme. Elles sont copiées en base à sa création, puis y vivent."""

# Une clé est stable et ne se réutilise jamais ; seul le nom affiché peut changer.
REGLAGES = {
    "etapes": [
        {"cle": "fiche", "nom": "Fiche", "passages": 4, "type": "item"},
        {"cle": "qcm", "nom": "QCM", "passages": 4, "type": "item"},
        {"cle": "dp", "nom": "DP", "passages": 1, "type": "item", "a_part": True, "apres": 3},
        {"cle": "ecos_fiche", "nom": "Fiche", "passages": 4, "type": "sdd"},
        {"cle": "ecos_qcm", "nom": "QCM", "passages": 4, "type": "sdd"},
        {
            "cle": "ecos_entrainement",
            "nom": "Entraînement",
            "passages": 2,
            "type": "sdd",
            "notee": True,
            "a_part": True,
        },
    ],
    "niveaux": [
        {"cle": "a_revoir", "nom": "À revoir", "couleur": "#f2937e"},
        {"cle": "moyen", "nom": "Moyen", "couleur": "#f0c25c"},
        {"cle": "acquis", "nom": "Acquis", "couleur": "#6fc29a"},
    ],
    "rythmes": [
        {"cle": "aucun", "nom": "Aucun", "par_semaine": 0},
        {"cle": "moitie", "nom": "Moitié", "par_semaine": 15},
        {"cle": "normal", "nom": "Normal", "par_semaine": 30},
        {"cle": "renforce", "nom": "Renforcé", "par_semaine": 45},
    ],
    "annees": ["2022-2023", "2023-2024", "2024-2025", "2025-2026"],
    "sessions": 2,
    "bareme": 20,
    "lisa": "https://livret.uness.fr/lisa/2026/",
}

# Teinte (degrés oklch) et ton des modules, dans l'ordre du programme ; un fichier peut fixer les siens.
COULEURS = [
    (245, "base"),
    (25, "base"),
    (300, "base"),
    (149, "soutenu"),
    (355, "base"),
    (205, "base"),
    (275, "base"),
    (128, "pastel"),
    (50, "pastel"),
    (225, "pastel"),
    (325, "base"),
]
TONS = ("base", "pastel", "soutenu")


def couleur(rang: int) -> tuple[int, str]:
    return COULEURS[rang % len(COULEURS)]
