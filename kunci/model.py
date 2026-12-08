"""Baca skema dari format editor dan urutkan dependensi secara konsisten."""

from dataclasses import dataclass
from itertools import groupby
import re


MAX_ATTRIBUTES = 12
MAX_DEPENDENCY_LINES = 80
MAX_EDITOR_CHARS = 8192
ATTRIBUTE = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,15}")


class InputError(ValueError):
    def __init__(self, field, message):
        super().__init__(message)
        self.field = field


@dataclass(frozen=True, order=True)
class Dependency:
    left: tuple[str, ...]
    right: str

    def as_text(self):
        return f"{', '.join(self.left) or '∅'} → {self.right}"


@dataclass(frozen=True)
class Schema:
    attributes: tuple[str, ...]
    dependencies: tuple[Dependency, ...]

    def editor_data(self):
        lines = []
        for left, group in groupby(self.dependencies, key=lambda dep: dep.left):
            right = ",".join(dep.right for dep in group)
            lines.append(f"{','.join(left) or '∅'}→{right}")
        return {
            "attributes": ", ".join(self.attributes),
            "dependencies": "\n".join(lines),
        }


def parse_attributes(value, field, label, *, allow_empty=False):
    if not isinstance(value, str) or len(value) > MAX_EDITOR_CHARS:
        raise InputError(field, f"{label} terlalu panjang atau bukan teks.")
    value = value.strip()
    if allow_empty and value == "∅":
        return ()
    if not value:
        raise InputError(field, f"{label} masih kosong.")
    pieces = value.split(",")
    if any(not piece.strip() for piece in pieces):
        raise InputError(field, f"{label} memuat nama kosong di antara koma atau setelah koma.")
    names = [token for piece in pieces for token in piece.split()]
    if any(not ATTRIBUTE.fullmatch(name) for name in names):
        raise InputError(field, f"{label} harus berisi nama atribut 1–16 karakter. Awali dengan huruf ASCII.")
    keys = tuple(sorted(name.upper() for name in names))
    if len(set(keys)) != len(keys):
        raise InputError(field, f"{label} memuat nama atribut rangkap.")
    if len(keys) > MAX_ATTRIBUTES:
        raise InputError(field, f"{label} boleh memuat paling banyak {MAX_ATTRIBUTES} atribut.")
    return keys


def parse_schema(attributes, dependencies):
    names = parse_attributes(attributes, "attributes", "Daftar atribut")
    if not isinstance(dependencies, str) or len(dependencies) > MAX_EDITOR_CHARS:
        raise InputError("dependencies", "Daftar dependensi terlalu panjang atau bukan teks.")
    lines = dependencies.splitlines()
    if len(lines) > MAX_DEPENDENCY_LINES:
        raise InputError("dependencies", f"Gunakan paling banyak {MAX_DEPENDENCY_LINES} baris dependensi.")
    known = set(names)
    rules = set()
    for index, line in enumerate(lines, 1):
        if not line.strip():
            continue
        label = f"Baris {index}"
        pieces = line.replace("→", "->").split("->")
        if len(pieces) != 2:
            raise InputError("dependencies", f"{label} harus berbentuk A, B → C.")
        left = parse_attributes(pieces[0], "dependencies", f"{label}, sisi kiri", allow_empty=True)
        right = parse_attributes(pieces[1], "dependencies", f"{label}, sisi kanan")
        unknown = sorted((set(left) | set(right)) - known)
        if unknown:
            raise InputError("dependencies", f"{label} memakai atribut {', '.join(unknown)} yang belum terdaftar.")
        rules.update(Dependency(left, item) for item in right if item not in left)
    return Schema(names, tuple(sorted(rules)))


def parse_seed(value, schema):
    if isinstance(value, str) and not value.strip() and len(value) <= MAX_EDITOR_CHARS:
        return ()
    names = parse_attributes(value, "seed", "Atribut awal", allow_empty=True)
    unknown = sorted(set(names) - set(schema.attributes))
    if unknown:
        raise InputError("seed", f"Atribut awal {', '.join(unknown)} tidak ditemukan dalam skema.")
    return names


def parse_name(value):
    if not isinstance(value, str):
        raise InputError("name", "Isi nama skema sebelum menyimpan.")
    value = value.strip()
    if not value or len(value) > 64 or not value.isprintable():
        raise InputError("name", "Isi nama skema 1–64 karakter dalam satu baris.")
    return value
