"""Personas for the tests. The live demo seeds only Khaled (flexi/seed.py);
the tests also need a new customer (reem) and a small mid-cycle plan (fahad)."""
from flexi.seed import PERSONAS as DEMO_PERSONAS

REEM = {
        "id": "reem", "name": "ريم", "tagline": "طالبة، أول مرة تبني باقتها", "phone": "05X XXX 4821",
        "profile": {
            "color": "#FBE7B5",
            "history": [
                {"data_gb": 17.0, "local_min": 150, "intl_min": 0},
                {"data_gb": 19.5, "local_min": 180, "intl_min": 0},
                {"data_gb": 20.5, "local_min": 170, "intl_min": 0},
            ],
            # Exam season: she streams lectures, so this cycle runs hotter than her history.
            "pace": {"data_gb": 0.85, "local_min": 7, "intl_min": 0},
        },
        "plan": None,
    }

FAHAD = {
        "id": "fahad", "name": "فهد", "tagline": "واتساب ومكالمات بس", "phone": "05X XXX 6310",
        "profile": {
            "color": "#F6DCD6",
            "history": [
                {"data_gb": 2.1, "local_min": 110, "intl_min": 0},
                {"data_gb": 2.4, "local_min": 130, "intl_min": 0},
                {"data_gb": 2.0, "local_min": 120, "intl_min": 0},
            ],
            "pace": {"data_gb": 0.08, "local_min": 4.5, "intl_min": 0},
        },
        "plan": {"spec": {"data_gb": 3, "local_min": 150, "intl_min": 0},
                 "cycle_no": 1, "day": 9, "past_topups": []},
    }

PERSONAS = [REEM, *DEMO_PERSONAS, FAHAD]
