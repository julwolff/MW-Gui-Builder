"""Convert standard or orthogonal Extended XYZ files to LAMMPS data files.

The first implementation deliberately targets `atom_style atomic`.  Charges,
bonds and force-field coefficients belong to later, explicitly modelled
extensions rather than being inferred from XYZ coordinates.
"""
from __future__ import annotations

import math
import re
from collections import OrderedDict
from pathlib import Path

# Standard atomic masses (u) for commonly encountered elements.  Keeping this
# table local avoids adding a runtime dependency for a small piece of metadata.
ATOMIC_MASSES = {
    "H": 1.008, "He": 4.002602, "Li": 6.94, "Be": 9.0121831,
    "B": 10.81, "C": 12.011, "N": 14.007, "O": 15.999,
    "F": 18.998403, "Ne": 20.1797, "Na": 22.989769, "Mg": 24.305,
    "Al": 26.981538, "Si": 28.085, "P": 30.973762, "S": 32.06,
    "Cl": 35.45, "Ar": 39.948, "K": 39.0983, "Ca": 40.078,
    "Sc": 44.955908, "Ti": 47.867, "V": 50.9415, "Cr": 51.9961,
    "Mn": 54.938044, "Fe": 55.845, "Co": 58.933194, "Ni": 58.6934,
    "Cu": 63.546, "Zn": 65.38, "Ga": 69.723, "Ge": 72.630,
    "As": 74.921595, "Se": 78.971, "Br": 79.904, "Kr": 83.798,
    "Rb": 85.4678, "Sr": 87.62, "Y": 88.90584, "Zr": 91.224,
    "Nb": 92.90637, "Mo": 95.95, "Ru": 101.07, "Rh": 102.9055,
    "Pd": 106.42, "Ag": 107.8682, "Cd": 112.414, "In": 114.818,
    "Sn": 118.710, "Sb": 121.760, "Te": 127.60, "I": 126.90447,
    "Xe": 131.293, "Cs": 132.905452, "Ba": 137.327, "La": 138.90547,
    "Ce": 140.116, "W": 183.84, "Pt": 195.084, "Au": 196.96657,
    "Hg": 200.592, "Pb": 207.2, "Bi": 208.98040,
}


def _parse_lattice(comment: str):
    match = re.search(r'\bLattice\s*=\s*"([^"]+)"', comment)
    if not match:
        return None
    try:
        values = [float(value) for value in match.group(1).split()]
    except ValueError as exc:
        raise ValueError("Extended XYZ Lattice contains a non-numeric value.") from exc
    if len(values) != 9 or not all(math.isfinite(v) for v in values):
        raise ValueError("Extended XYZ Lattice must contain exactly 9 finite values.")
    return [values[0:3], values[3:6], values[6:9]]


def read_xyz(path):
    """Read XYZ coordinates and optional orthogonal Extended XYZ lattice."""
    path = Path(path)
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise ValueError(f"Cannot read input file '{path}': {exc}") from exc
    if len(lines) < 2:
        raise ValueError("XYZ file must contain an atom count and a comment line.")
    try:
        atom_count = int(lines[0].strip())
    except ValueError as exc:
        raise ValueError("The first XYZ line must contain an integer atom count.") from exc
    if atom_count <= 0:
        raise ValueError("XYZ atom count must be greater than zero.")
    properties = re.search(r'\\bProperties=([^\\s]+)', lines[1])
    if properties:
        descriptor = properties.group(1).strip('"')
        if not descriptor.startswith("species:S:1:pos:R:3"):
            raise ValueError(
                "Unsupported Extended XYZ Properties layout; expected species:S:1:pos:R:3 first."
            )

    atom_lines = lines[2:]
    if len(atom_lines) != atom_count:
        raise ValueError(
            f"XYZ declares {atom_count} atoms but contains {len(atom_lines)} atom lines."
        )

    atoms = []
    for line_number, line in enumerate(atom_lines, start=3):
        fields = line.split()
        if len(fields) < 4:
            raise ValueError(f"Invalid XYZ atom line {line_number}: expected element and x y z.")
        element = fields[0]
        if element not in ATOMIC_MASSES:
            raise ValueError(f"Unknown chemical element '{element}' on line {line_number}.")
        try:
            xyz = tuple(float(value) for value in fields[1:4])
        except ValueError as exc:
            raise ValueError(f"Non-numeric coordinates on XYZ line {line_number}.") from exc
        if not all(math.isfinite(value) for value in xyz):
            raise ValueError(f"Non-finite coordinates on XYZ line {line_number}.")
        atoms.append((element, *xyz))

    return atoms, _parse_lattice(lines[1])


def _box_bounds(atoms, margin, box_mode, lattice):
    if not math.isfinite(margin) or margin < 0:
        raise ValueError("Box margin must be a finite, non-negative number.")
    if box_mode == "preserve":
        if lattice is None:
            raise ValueError("Preserve box mode requires an Extended XYZ Lattice attribute.")
        tolerance = 1e-10
        if any(abs(lattice[i][j]) > tolerance for i in range(3) for j in range(3) if i != j):
            raise ValueError(
                "Only axis-aligned orthogonal Extended XYZ boxes are supported currently."
            )
        lengths = [lattice[i][i] for i in range(3)]
        if any(length <= 0 for length in lengths):
            raise ValueError("Extended XYZ box lengths must be positive.")
        return [(0.0, length) for length in lengths]
    if box_mode != "automatic":
        raise ValueError("box_mode must be 'automatic' or 'preserve'.")

    bounds = []
    for axis in range(3):
        values = [atom[axis + 1] for atom in atoms]
        low, high = min(values) - margin, max(values) + margin
        if high - low <= 0:
            raise ValueError(
                "The simulation box has zero length on an axis; use a positive box margin."
            )
        bounds.append((low, high))
    return bounds


def write_lammps_data(atoms, output_path, margin=2.0, box_mode="automatic", lattice=None):
    """Write a LAMMPS data file compatible with `atom_style atomic`."""
    if not atoms:
        raise ValueError("Cannot write a LAMMPS data file without atoms.")
    bounds = _box_bounds(atoms, margin, box_mode, lattice)

    elements = list(OrderedDict.fromkeys(atom[0] for atom in atoms))
    type_ids = {element: index for index, element in enumerate(elements, start=1)}
    output = Path(output_path)
    lines = [
        "LAMMPS data file generated by MW-Gui-Builder",
        "",
        f"{len(atoms)} atoms",
        f"{len(elements)} atom types",
        "",
        f"{bounds[0][0]:.10f} {bounds[0][1]:.10f} xlo xhi",
        f"{bounds[1][0]:.10f} {bounds[1][1]:.10f} ylo yhi",
        f"{bounds[2][0]:.10f} {bounds[2][1]:.10f} zlo zhi",
        "",
        "Masses",
        "",
    ]
    for element in elements:
        lines.append(f"{type_ids[element]} {ATOMIC_MASSES[element]:.8f} # {element}")
    lines.extend(["", "Atoms # atomic", ""])
    for atom_id, atom in enumerate(atoms, start=1):
        element, x, y, z = atom
        lines.append(f"{atom_id} {type_ids[element]} {x:.10f} {y:.10f} {z:.10f}")
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output


def convert_xyz_to_lammps(input_path, output_path, margin=2.0, box_mode="automatic"):
    """Convert an XYZ file to a LAMMPS `.data` file and return its path."""
    atoms, lattice = read_xyz(input_path)
    return write_lammps_data(
        atoms, output_path, margin=margin, box_mode=box_mode, lattice=lattice
    )
