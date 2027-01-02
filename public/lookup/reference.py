"""Reference facts answered without network access."""

import re
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

# symbol: (atomic number, name, standard atomic weight in u; synthetic elements
# use the mass number of their longest-lived isotope)
ELEMENTS = {
    "H": (1, "Hydrogen", 1.008), "He": (2, "Helium", 4.003), "Li": (3, "Lithium", 6.94), "Be": (4, "Beryllium", 9.012),
    "B": (5, "Boron", 10.81), "C": (6, "Carbon", 12.011), "N": (7, "Nitrogen", 14.007), "O": (8, "Oxygen", 15.999),
    "F": (9, "Fluorine", 18.998), "Ne": (10, "Neon", 20.180), "Na": (11, "Sodium", 22.990), "Mg": (12, "Magnesium", 24.305),
    "Al": (13, "Aluminium", 26.982), "Si": (14, "Silicon", 28.085), "P": (15, "Phosphorus", 30.974), "S": (16, "Sulfur", 32.06),
    "Cl": (17, "Chlorine", 35.45), "Ar": (18, "Argon", 39.948), "K": (19, "Potassium", 39.098), "Ca": (20, "Calcium", 40.078),
    "Sc": (21, "Scandium", 44.956), "Ti": (22, "Titanium", 47.867), "V": (23, "Vanadium", 50.942), "Cr": (24, "Chromium", 51.996),
    "Mn": (25, "Manganese", 54.938), "Fe": (26, "Iron", 55.845), "Co": (27, "Cobalt", 58.933), "Ni": (28, "Nickel", 58.693),
    "Cu": (29, "Copper", 63.546), "Zn": (30, "Zinc", 65.38), "Ga": (31, "Gallium", 69.723), "Ge": (32, "Germanium", 72.630),
    "As": (33, "Arsenic", 74.922), "Se": (34, "Selenium", 78.971), "Br": (35, "Bromine", 79.904), "Kr": (36, "Krypton", 83.798),
    "Rb": (37, "Rubidium", 85.468), "Sr": (38, "Strontium", 87.62), "Y": (39, "Yttrium", 88.906), "Zr": (40, "Zirconium", 91.224),
    "Nb": (41, "Niobium", 92.906), "Mo": (42, "Molybdenum", 95.95), "Tc": (43, "Technetium", 98), "Ru": (44, "Ruthenium", 101.07),
    "Rh": (45, "Rhodium", 102.906), "Pd": (46, "Palladium", 106.42), "Ag": (47, "Silver", 107.868), "Cd": (48, "Cadmium", 112.414),
    "In": (49, "Indium", 114.818), "Sn": (50, "Tin", 118.710), "Sb": (51, "Antimony", 121.760), "Te": (52, "Tellurium", 127.60),
    "I": (53, "Iodine", 126.904), "Xe": (54, "Xenon", 131.293), "Cs": (55, "Caesium", 132.905), "Ba": (56, "Barium", 137.327),
    "La": (57, "Lanthanum", 138.905), "Ce": (58, "Cerium", 140.116), "Pr": (59, "Praseodymium", 140.908), "Nd": (60, "Neodymium", 144.242),
    "Pm": (61, "Promethium", 145), "Sm": (62, "Samarium", 150.362), "Eu": (63, "Europium", 151.964), "Gd": (64, "Gadolinium", 157.253),
    "Tb": (65, "Terbium", 158.925), "Dy": (66, "Dysprosium", 162.500), "Ho": (67, "Holmium", 164.930), "Er": (68, "Erbium", 167.259),
    "Tm": (69, "Thulium", 168.934), "Yb": (70, "Ytterbium", 173.045), "Lu": (71, "Lutetium", 174.967), "Hf": (72, "Hafnium", 178.486),
    "Ta": (73, "Tantalum", 180.948), "W": (74, "Tungsten", 183.84), "Re": (75, "Rhenium", 186.207), "Os": (76, "Osmium", 190.23),
    "Ir": (77, "Iridium", 192.217), "Pt": (78, "Platinum", 195.084), "Au": (79, "Gold", 196.967), "Hg": (80, "Mercury", 200.592),
    "Tl": (81, "Thallium", 204.38), "Pb": (82, "Lead", 207.2), "Bi": (83, "Bismuth", 208.980), "Po": (84, "Polonium", 209),
    "At": (85, "Astatine", 210), "Rn": (86, "Radon", 222), "Fr": (87, "Francium", 223), "Ra": (88, "Radium", 226),
    "Ac": (89, "Actinium", 227), "Th": (90, "Thorium", 232.038), "Pa": (91, "Protactinium", 231.036), "U": (92, "Uranium", 238.029),
    "Np": (93, "Neptunium", 237), "Pu": (94, "Plutonium", 244), "Am": (95, "Americium", 243), "Cm": (96, "Curium", 247),
    "Bk": (97, "Berkelium", 247), "Cf": (98, "Californium", 251), "Es": (99, "Einsteinium", 252), "Fm": (100, "Fermium", 257),
    "Md": (101, "Mendelevium", 258), "No": (102, "Nobelium", 259), "Lr": (103, "Lawrencium", 266), "Rf": (104, "Rutherfordium", 267),
    "Db": (105, "Dubnium", 268), "Sg": (106, "Seaborgium", 269), "Bh": (107, "Bohrium", 270), "Hs": (108, "Hassium", 269),
    "Mt": (109, "Meitnerium", 278), "Ds": (110, "Darmstadtium", 281), "Rg": (111, "Roentgenium", 282), "Cn": (112, "Copernicium", 285),
    "Nh": (113, "Nihonium", 286), "Fl": (114, "Flerovium", 289), "Mc": (115, "Moscovium", 290), "Lv": (116, "Livermorium", 293),
    "Ts": (117, "Tennessine", 294), "Og": (118, "Oganesson", 294),
}

# name: (symbol, value, unit); exact values follow the 2019 SI definitions,
# the others are CODATA 2018.
CONSTANTS = {
    "speed of light": ("c", 299792458.0, "m/s"),
    "planck constant": ("h", 6.62607015e-34, "J s"),
    "reduced planck constant": ("hbar", 1.054571817e-34, "J s"),
    "boltzmann constant": ("k", 1.380649e-23, "J/K"),
    "avogadro constant": ("N_A", 6.02214076e23, "1/mol"),
    "elementary charge": ("e", 1.602176634e-19, "C"),
    "electron volt": ("eV", 1.602176634e-19, "J"),
    "faraday constant": ("F", 96485.33212, "C/mol"),
    "gas constant": ("R", 8.314462618, "J/(mol K)"),
    "stefan-boltzmann constant": ("sigma", 5.670374419e-8, "W/(m^2 K^4)"),
    "electron mass": ("m_e", 9.1093837015e-31, "kg"),
    "proton mass": ("m_p", 1.67262192369e-27, "kg"),
    "neutron mass": ("m_n", 1.67492749804e-27, "kg"),
    "atomic mass unit": ("u", 1.66053906660e-27, "kg"),
    "vacuum permittivity": ("epsilon_0", 8.8541878128e-12, "F/m"),
    "vacuum permeability": ("mu_0", 1.25663706212e-6, "N/A^2"),
    "gravitational constant": ("G", 6.67430e-11, "m^3/(kg s^2)"),
    "rydberg constant": ("R_inf", 10973731.568160, "1/m"),
    "hartree energy": ("E_h", 4.3597447222071e-18, "J"),
    "bohr radius": ("a_0", 5.29177210903e-11, "m"),
    "fine structure constant": ("alpha", 7.2973525693e-3, ""),
    "standard gravity": ("g", 9.80665, "m/s^2"),
    "standard atmosphere": ("atm", 101325.0, "Pa"),
    "molar volume at 0 C and 1 atm": ("V_m", 22.41396954e-3, "m^3/mol"),
}

ALIASES = {
    "c": "speed of light", "h": "planck constant", "hbar": "reduced planck constant", "ℏ": "reduced planck constant",
    "k": "boltzmann constant", "kb": "boltzmann constant", "k_b": "boltzmann constant", "na": "avogadro constant",
    "n_a": "avogadro constant", "e": "elementary charge", "ev": "electron volt", "f": "faraday constant", "r": "gas constant",
    "sigma": "stefan-boltzmann constant", "me": "electron mass", "m_e": "electron mass", "mp": "proton mass",
    "m_p": "proton mass", "mn": "neutron mass", "m_n": "neutron mass", "amu": "atomic mass unit", "u": "atomic mass unit",
    "epsilon0": "vacuum permittivity", "epsilon_0": "vacuum permittivity", "eps0": "vacuum permittivity", "mu0": "vacuum permeability",
    "mu_0": "vacuum permeability", "rydberg": "rydberg constant", "r_inf": "rydberg constant", "a0": "bohr radius", "a_0": "bohr radius",
    "g": "standard gravity", "atm": "standard atmosphere", "alpha": "fine structure constant",
}


class ReferenceError(Exception):
    """The requested fact is not in the local data."""


def now(
    zone: str | None = None,
) -> str:
    """Describe the current date and time, optionally in a given time zone.

    Args:
        zone (str | None): IANA time zone such as "Asia/Shanghai"; None uses the local zone.

    Returns:
        str: Local time, the weekday and the UTC time.

    Raises:
        ReferenceError: If the time zone is unknown.
    """
    try:
        local = datetime.now().astimezone() if zone is None else datetime.now(ZoneInfo(zone))
    except Exception:
        raise ReferenceError(f"Unknown time zone {zone!r}") from None
    utc = datetime.now(timezone.utc)
    weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    return f"{local.strftime('%Y-%m-%d %H:%M')} ({weekdays[local.weekday()]}, UTC{local.strftime('%z')}); {utc.strftime('%Y-%m-%d %H:%M')} UTC"


def holiday(
    day: str,
    country: str = "CN",
) -> dict:
    """Check a date, or list a whole year, against the public holiday calendar.

    Args:
        day (str): Date in ISO form such as "2026-10-01", or a four-digit year.
        country (str): ISO 3166-1 alpha-2 country code.

    Returns:
        dict: For a date: date, weekday, holiday name and whether it is a weekend.
        For a year: the year and all holidays as (date, name) pairs.

    Raises:
        ReferenceError: If the date or the country is unknown.
    """
    import holidays

    text = day.strip()
    code = country.strip().upper()
    try:
        date_value = None if re.fullmatch(r"\d{4}", text) else date.fromisoformat(text)
        year = date_value.year if date_value else int(text)
        calendar = holidays.country_holidays(code, years=year, language="zh_CN" if code == "CN" else None)
    except ValueError:
        raise ReferenceError(f"Use a date in the form YYYY-MM-DD or a four-digit year, not {day!r}") from None
    except Exception:
        raise ReferenceError(f"No holiday calendar for {country!r}") from None
    if date_value is None:
        listed = sorted((when.isoformat(), name) for when, name in calendar.items())
        return {"year": year, "country": code, "holidays": listed}
    name = calendar.get(date_value)
    weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    return {"date": date_value.isoformat(), "weekday": weekdays[date_value.weekday()],
            "name": name or "", "weekend": date_value.weekday() >= 5}


def element(
    key: str,
) -> dict:
    """Look up an element by symbol, atomic number or English name.

    Args:
        key (str): For example "Si", "14" or "silicon".

    Returns:
        dict: Symbol, name, atomic number and atomic weight.

    Raises:
        ReferenceError: If no element matches.
    """
    text = key.strip()
    lowered = text.lower()
    symbol = text if text in ELEMENTS else text[:1].upper() + text[1:].lower()
    if symbol not in ELEMENTS:
        if text.isdigit() and int(text) in range(1, 119):
            symbol = next(item for item, value in ELEMENTS.items() if value[0] == int(text))
        else:
            symbol = next((item for item, value in ELEMENTS.items() if value[1].lower() == lowered), "")
    if not symbol:
        raise ReferenceError(f"No chemical element matches {key!r}")
    number, name, mass = ELEMENTS[symbol]
    return {"symbol": symbol, "name": name, "number": number, "mass": mass}


def constant(
    key: str,
) -> dict:
    """Look up a physical constant by name, symbol or alias.

    Args:
        key (str): For example "boltzmann", "k" or "N_A".

    Returns:
        dict: Name, symbol, value and unit.

    Raises:
        ReferenceError: If no constant matches.
    """
    text = re.sub(r"\s+", " ", key.strip())
    name = ALIASES.get(text) or ALIASES.get(text.lower()) or text.lower()
    if name not in CONSTANTS:
        raise ReferenceError(f"No constant matches {key!r}")
    symbol, value, unit = CONSTANTS[name]
    return {"name": name, "symbol": symbol, "value": value, "unit": unit}


def constants() -> list:
    """List the constants in the local data.

    Returns:
        list: Names of every constant.
    """
    return sorted(CONSTANTS)
