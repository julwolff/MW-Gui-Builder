import pytest

from mw_gui_builder.core.xyz2lammps import (
    ATOMIC_MASSES,
    convert_xyz_to_lammps,
    read_xyz,
    write_lammps_data,
)


def test_standard_xyz_to_lammps(tmp_path):
    source = tmp_path / "water.xyz"
    target = tmp_path / "water.data"
    source.write_text(
        "3\nwater molecule\nO 0.0 0.0 0.0\nH 0.9 0.0 0.0\nH -0.3 0.8 0.0\n",
        encoding="utf-8",
    )

    convert_xyz_to_lammps(source, target, margin=2.0)

    content = target.read_text(encoding="utf-8")
    assert "3 atoms" in content
    assert "2 atom types" in content
    assert "-2.3000000000 2.9000000000 xlo xhi" in content
    assert "1 15.99900000 # O" in content
    assert "2 1.00800000 # H" in content
    assert "Atoms # atomic" in content
    assert "1 1 0.0000000000 0.0000000000 0.0000000000" in content


def test_element_types_follow_first_appearance(tmp_path):
    atoms = [("Mn", 0.0, 0.0, 0.0), ("O", 1.0, 0.0, 0.0), ("Mn", 2.0, 0.0, 0.0)]
    target = tmp_path / "oxide.data"
    write_lammps_data(atoms, target, margin=1.0)
    content = target.read_text(encoding="utf-8")
    assert "1 54.93804400 # Mn" in content
    assert "2 15.99900000 # O" in content
    assert "3 atoms" in content


def test_extended_xyz_preserves_orthogonal_lattice(tmp_path):
    source = tmp_path / "periodic.xyz"
    target = tmp_path / "periodic.data"
    source.write_text(
        '2\nLattice="10 0 0 0 12 0 0 0 14" Properties=species:S:1:pos:R:3 pbc="T T T"\n'
        "Li 1 2 3\nO 4 5 6\n",
        encoding="utf-8",
    )
    atoms, lattice = read_xyz(source)
    assert len(atoms) == 2
    assert lattice[1][1] == 12.0

    convert_xyz_to_lammps(source, target, box_mode="preserve")
    content = target.read_text(encoding="utf-8")
    assert "0.0000000000 10.0000000000 xlo xhi" in content
    assert "0.0000000000 12.0000000000 ylo yhi" in content
    assert "0.0000000000 14.0000000000 zlo zhi" in content


def test_preserve_requires_extended_xyz_lattice(tmp_path):
    source = tmp_path / "plain.xyz"
    source.write_text("1\nplain\nH 0 0 0\n", encoding="utf-8")
    with pytest.raises(ValueError, match="requires an Extended XYZ Lattice"):
        convert_xyz_to_lammps(source, tmp_path / "plain.data", box_mode="preserve")


def test_rejects_triclinic_lattice_for_now(tmp_path):
    atoms = [("O", 0.0, 0.0, 0.0)]
    lattice = [[10.0, 1.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 10.0]]
    with pytest.raises(ValueError, match="orthogonal"):
        write_lammps_data(atoms, tmp_path / "triclinic.data", box_mode="preserve", lattice=lattice)


@pytest.mark.parametrize(
    "contents, message",
    [
        ("", "atom count"),
        ("not-an-integer\ncomment\n", "integer atom count"),
        ("2\ncomment\nH 0 0 0\n", "declares 2 atoms"),
        ("1\ncomment\nXx 0 0 0\n", "Unknown chemical element"),
        ("1\ncomment\nH a 0 0\n", "Non-numeric coordinates"),
        ("1\ncomment\nH nan 0 0\n", "Non-finite coordinates"),
    ],
)
def test_invalid_xyz_is_rejected(tmp_path, contents, message):
    source = tmp_path / "invalid.xyz"
    source.write_text(contents, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        read_xyz(source)


def test_negative_margin_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="non-negative"):
        write_lammps_data([("O", 0, 0, 0)], tmp_path / "bad.data", margin=-1)


def test_zero_extent_requires_positive_margin(tmp_path):
    with pytest.raises(ValueError, match="zero length"):
        write_lammps_data([("O", 0, 0, 0)], tmp_path / "bad.data", margin=0)


def test_atomic_masses_include_material_elements():
    assert ATOMIC_MASSES["Li"] == pytest.approx(6.94)
    assert ATOMIC_MASSES["Mn"] == pytest.approx(54.938044)
    assert ATOMIC_MASSES["O"] == pytest.approx(15.999)


def test_rejects_unsupported_extended_xyz_property_order(tmp_path):
    source = tmp_path / "unsupported.xyz"
    source.write_text(
        '1\\nLattice="10 0 0 0 10 0 0 0 10" Properties=pos:R:3:species:S:1\\n'
        "0 0 0 O\\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Unsupported Extended XYZ Properties layout"):
        read_xyz(source)
