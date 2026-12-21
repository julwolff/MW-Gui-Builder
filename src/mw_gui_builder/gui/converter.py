# -*- coding: utf-8 -*-
"""GUI for converting XYZ structures to MetalWalls or LAMMPS formats."""

import os
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from mw_gui_builder.core.xyz2inp import (
    extract_lines_as_a_list,
    formate_lines,
    convert_list_from_int_to_string,
    mw_writting,
)
from mw_gui_builder.core.xyz2lammps import convert_xyz_to_lammps


class GuiConverter:
    """Convert XYZ structures to MetalWalls .inpt or LAMMPS .data files."""

    ANG_TO_BOHR_CONV = 1.890
    MARGIN = 1.0

    def __init__(self, master: tk.Tk):
        self.master = master
        self.master.title("XYZ Structure Converter")
        self._init_variables()
        self._build_widgets()

    def _init_variables(self):
        self.input_path_var = tk.StringVar()
        self.output_name_var = tk.StringVar()
        self.output_format_var = tk.StringVar(value="MetalWalls (.inpt)")
        self.box_mode_var = tk.StringVar(value="automatic")
        self.margin_var = tk.StringVar(value="2.0")

    def _build_widgets(self):
        frm = ttk.Frame(self.master, padding=10)
        frm.grid(sticky="nsew")

        ttk.Label(frm, text="Input .xyz file:").grid(row=0, column=0, sticky="w")
        ttk.Entry(frm, textvariable=self.input_path_var, width=50).grid(
            row=0, column=1, sticky="ew"
        )
        ttk.Button(frm, text="Browse", command=self._browse_input_file).grid(
            row=0, column=2, padx=5
        )

        ttk.Label(frm, text="Output format:").grid(row=1, column=0, sticky="w")
        format_box = ttk.Combobox(
            frm,
            textvariable=self.output_format_var,
            values=("MetalWalls (.inpt)", "LAMMPS (.data)"),
            state="readonly",
        )
        format_box.grid(row=1, column=1, columnspan=2, sticky="ew")
        format_box.bind("<<ComboboxSelected>>", self._update_format_options)

        ttk.Label(frm, text="Output file name:").grid(row=2, column=0, sticky="w")
        ttk.Entry(frm, textvariable=self.output_name_var, width=50).grid(
            row=2, column=1, columnspan=2, sticky="ew"
        )

        self.options_frame = ttk.LabelFrame(frm, text="LAMMPS box options", padding=8)
        self.options_frame.grid(row=3, column=0, columnspan=3, sticky="ew", pady=6)
        ttk.Label(self.options_frame, text="Box:").grid(row=0, column=0, sticky="w")
        ttk.Combobox(
            self.options_frame,
            textvariable=self.box_mode_var,
            values=("automatic", "preserve"),
            state="readonly",
            width=14,
        ).grid(row=0, column=1, sticky="w", padx=5)
        ttk.Label(self.options_frame, text="Automatic box margin (Å):").grid(
            row=1, column=0, sticky="w"
        )
        ttk.Entry(self.options_frame, textvariable=self.margin_var, width=10).grid(
            row=1, column=1, sticky="w", padx=5
        )
        ttk.Label(
            self.options_frame,
            text="Preserve requires an axis-aligned orthogonal Extended XYZ Lattice.",
        ).grid(row=2, column=0, columnspan=2, sticky="w")

        self.progress = ttk.Label(frm, text="")
        self.progress.grid(row=4, column=0, columnspan=3, pady=5)
        ttk.Button(frm, text="Convert", command=self.launch).grid(
            row=5, column=0, columnspan=3, pady=10
        )
        frm.columnconfigure(1, weight=1)
        self._update_format_options()

    def _update_format_options(self, _event=None):
        if self.output_format_var.get().startswith("LAMMPS"):
            self.options_frame.grid()
        else:
            self.options_frame.grid_remove()

    def _browse_input_file(self):
        path = filedialog.askopenfilename(filetypes=[("XYZ files", "*.xyz")])
        if path:
            self.input_path_var.set(path)
            if not self.output_name_var.get().strip():
                self.output_name_var.set(Path(path).stem)

    @staticmethod
    def _with_extension(name, extension):
        path = Path(name)
        if path.suffix.lower() in {".inp", ".inpt", ".data"}:
            path = path.with_suffix(extension)
        elif not path.suffix:
            path = path.with_suffix(extension)
        else:
            raise ValueError(f"Output filename must use the {extension} extension.")
        return str(path)

    def launch(self):
        """Convert the selected XYZ file using the chosen output format."""
        input_path = self.input_path_var.get().strip()
        output_name = self.output_name_var.get().strip()
        if not input_path or not output_name:
            messagebox.showerror("Error", "Please provide an input file and output filename.")
            return
        if not os.path.isfile(input_path):
            messagebox.showerror("Error", f"The file '{input_path}' does not exist.")
            return

        is_lammps = self.output_format_var.get().startswith("LAMMPS")
        extension = ".data" if is_lammps else ".inpt"
        try:
            output_path = self._with_extension(output_name, extension)
            if os.path.exists(output_path):
                if not messagebox.askyesno(
                    "Overwrite file?", f"'{output_path}' already exists. Overwrite it?"
                ):
                    return

            self.progress.config(text="Converting...")
            self.master.update_idletasks()

            if is_lammps:
                try:
                    margin = float(self.margin_var.get())
                except ValueError as exc:
                    raise ValueError("Box margin must be a valid number.") from exc
                convert_xyz_to_lammps(
                    input_path,
                    output_path,
                    margin=margin,
                    box_mode=self.box_mode_var.get(),
                )
            else:
                with open(input_path, "r", encoding="utf-8") as source:
                    lines = source.readlines()
                if len(lines) < 2:
                    raise ValueError("XYZ file must contain an atom count and a comment line.")
                try:
                    atom_number = int(lines[0].split()[0])
                except (ValueError, IndexError) as exc:
                    raise ValueError("Invalid XYZ atom count.") from exc
                if len(lines[2:]) != atom_number:
                    raise ValueError(
                        f"XYZ declares {atom_number} atoms but contains {len(lines[2:])} atom lines."
                    )
                try:
                    electrode_atom_number = int(lines[1].split()[8])
                except (IndexError, ValueError):
                    electrode_atom_number = 0
                    messagebox.showwarning(
                        "Warning", "Number of electrode atoms not found. Set to 0."
                    )
                coordinates = [line.split() for line in lines[2:]]
                if any(len(row) < 4 for row in coordinates):
                    raise ValueError("An XYZ atom line has fewer than four columns.")
                x = [float(row[1]) for row in coordinates]
                y = [float(row[2]) for row in coordinates]
                z = [float(row[3]) for row in coordinates]
                if not x:
                    raise ValueError("XYZ file contains no atoms.")
                x_box = (max(x) + self.MARGIN) * self.ANG_TO_BOHR_CONV
                y_box = (max(y) + self.MARGIN) * self.ANG_TO_BOHR_CONV
                z_box = (max(z) + self.MARGIN) * self.ANG_TO_BOHR_CONV
                header = convert_list_from_int_to_string(
                    [atom_number, electrode_atom_number, x_box, y_box, z_box]
                )
                atom_lines = extract_lines_as_a_list(input_path)
                formatted_atoms = formate_lines(atom_lines)
                mw_writting(input_path, output_path, formatted_atoms, header)

            self.progress.config(text="Conversion completed")
            messagebox.showinfo("Success", f"File successfully converted to '{output_path}'")
        except Exception as exc:
            self.progress.config(text="Conversion error")
            messagebox.showerror("Conversion Error", f"An error occurred:\n{exc}")


if __name__ == "__main__":
    root = tk.Tk()
    GuiConverter(root)
    root.mainloop()
