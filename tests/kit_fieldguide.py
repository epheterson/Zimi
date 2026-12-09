"""Shared by the modules that build on fieldguide: what they take from it lives here, so no test module imports another."""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
LANGS = ("en", "es", "fr", "de", "pt", "ru", "ar", "he", "hi", "zh")
TYPED = {
    "bleeding": {
        "en": [
            "bleeding",
            "tourniquet",
            "how to stop bleeding",
            "Stop Bleeding!",
            "my friend is bleeding",
            "blood",
        ],
        "fr": ["saignement", "il saigne"],
        "de": ["blutung", "blutet"],
        "es": ["sangrando", "sangrado"],
        "ru": ["кровотечение"],
        "ar": ["ينزف"],
        "zh": ["止血"],
    },
    "water": {
        "en": ["drinking water", "purify water", "boil water", "thirsty"],
        "es": ["agua potable", "purificar agua"],
        "de": ["wasser abkochen", "trinkwasser"],
        "ru": ["питьевая вода"],
        "zh": ["饮用水"],
    },
    "lost": {
        "en": [
            "i am lost",
            "i'm lost",
            "which way is south",
            "which way is north",
            "no gps",
        ],
        "es": ["estoy perdido"],
        "zh": ["迷路", "我迷路了"],
    },
    "cold": {
        "en": ["hypothermia", "frostbite", "he has hypothermia"],
        "es": ["hipotermia"],
        "de": ["unterkühlung"],
        "zh": ["低温症"],
    },
    "heat": {
        "en": ["heat stroke", "dehydration"],
        "es": ["golpe de calor"],
        "de": ["hitzschlag"],
    },
    "not_breathing": {
        "en": ["cpr", "not breathing", "he is not breathing", "she stopped breathing"],
        "es": ["reanimación", "no respira"],
    },
    "heart_attack": {
        "en": ["heart attack", "chest pain", "i think i am having a heart attack"],
        "es": ["infarto"],
        "de": ["herzinfarkt"],
    },
    "burns": {
        "en": ["scald", "clothes on fire", "my clothes are on fire"],
        "es": ["quemadura"],
        "fr": ["brûlure"],
    },
    "shock": {
        "en": ["going into shock", "signs of shock"],
        "es": ["estado de choque"],
        "fr": ["état de choc"],
    },
    "recovery_position": {
        "en": ["unconscious", "recovery position", "he passed out"],
        "de": ["bewusstlos"],
    },
    "emergency_call": {"en": ["call 911", "what to tell 911", "how to call 911"]},
    "broken_bone": {
        "en": ["broken leg", "broken arm", "how to splint"],
        "de": ["beinbruch"],
    },
    "bites": {
        "en": ["snake bite", "bee sting", "bitten by a snake"],
        "de": ["schlangenbiss"],
    },
    "allergic": {"en": ["allergic reaction", "anaphylaxis", "epipen"]},
    "poison": {
        "en": ["poisoning", "poison control", "my child swallowed bleach"],
        "de": ["vergiftung"],
    },
    "carbon_monoxide": {
        "en": ["carbon monoxide", "co poisoning", "carbon monoxide detector"]
    },
    "shelter": {"en": ["build a shelter", "make a fire", "stay warm"]},
    "food": {"en": ["preserve food", "hungry", "food safety"]},
    "signal": {"en": ["signal for help", "sos", "distress signal"]},
    "flood": {
        "en": ["flood", "flash flood", "water rising", "the water is rising"],
        "es": ["inundación"],
        "de": ["hochwasser"],
    },
    "earthquake": {
        "en": ["earthquake", "aftershock"],
        "es": ["terremoto"],
        "zh": ["地震"],
    },
    "wildfire": {"en": ["wildfire", "forest fire"], "es": ["incendio forestal"]},
    "storm": {"en": ["tornado", "hurricane", "thunderstorm"], "fr": ["ouragan"]},
    "power_out": {
        "en": ["power outage", "blackout", "no power"],
        "de": ["stromausfall"],
        "es": ["apagón"],
    },
}
# A bare word that could be about anything is a small link, never the card.
AMBIGUOUS = {
    "water": "water",
    "signal": "signal",
    "storm": "storm",
    "food": "food",
    "fire": "wildfire",
    "generator": "power_out",
    "shock": "shock",
    "cold": "cold",
    "burn": "burns",
    "lost": "lost",
    "shelter": "shelter",
}
# What a frightened person types, which must reach the card that answers it.
SENTENCES = {
    "cut leg": "bleeding",
    "cut finger": "bleeding",
    "bleeding hand": "bleeding",
    "my friend has a deep cut": "bleeding",
    "i cant breathe": "choking",
    "i can't breathe": "choking",
    "heimlich": "choking",
    "something stuck in throat": "choking",
    "stay put": "lost",
    "lost at night": "lost",
}
CHOKING_WORDS = [
    "choking",
    "he is choking",
    "heimlich",
    "heimlich maneuver",
    "can't breathe",
    "i cant breathe",
    "I can't breathe",
    "something stuck in throat",
    "something is stuck in my throat",
]
# Searches that are about something else and must get nothing.
NOT_ABOUT_HELP = [
    "sed",
    "brand",
    "generator docs",
    "signal processing",
    "water cycle",
    "the lost city of atlantis",
    "burn notice",
    "heat pump installation",
    "food network",
    "storm of the century lyrics",
    "cold war",
    "shock absorber",
    "knots",
    "python tutorial",
    "wikipedia",
    "",
    "   ",
    "x" * 200,
]
