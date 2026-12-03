"""Fenêtre de préparation d'un PDF d'impression en tas."""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from pdf_builder import (
    MAX_STACKS,
    Mode,
    PdfBuildError,
    Stack,
    build_pdf,
    output_page_count,
    source_page_count,
)


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Préparation d'impression")
        self.minsize(680, 520)
        self.geometry("760x580")

        self.source_path: Path | None = None
        self.source_pages: int | None = None
        self._rows: list[dict] = []
        self._syncing = False
        self._generating = False

        self.mode = tk.StringVar(value=Mode.SEPARATOR.value)
        self.stack_count = tk.StringVar(value="1")
        self.file_var = tk.StringVar()

        self._build()
        self._sync_rows()

    def _build(self) -> None:
        root = ttk.Frame(self, padding=12)
        root.pack(fill="both", expand=True)
        root.columnconfigure(1, weight=1)

        ttk.Label(root, text="Fichier PDF").grid(row=0, column=0, sticky="w")
        ttk.Entry(root, textvariable=self.file_var, state="readonly").grid(
            row=0, column=1, sticky="ew", padx=(8, 8)
        )
        ttk.Button(root, text="Parcourir…", command=self._choose_file).grid(row=0, column=2)

        self.doc_label = ttk.Label(root, text="Aucun fichier")
        self.doc_label.grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 8))

        mode_frame = ttk.LabelFrame(root, text="Mode de séparation", padding=8)
        mode_frame.grid(row=2, column=0, columnspan=3, sticky="ew")
        ttk.Radiobutton(
            mode_frame,
            text="Feuille de séparation",
            value=Mode.SEPARATOR.value,
            variable=self.mode,
            command=self._on_mode,
        ).pack(side="left", padx=(0, 16))
        ttk.Radiobutton(
            mode_frame,
            text="Rotation 180°",
            value=Mode.ROTATE.value,
            variable=self.mode,
            command=self._on_mode,
        ).pack(side="left")

        count_row = ttk.Frame(root)
        count_row.grid(row=3, column=0, columnspan=3, sticky="w", pady=8)
        ttk.Label(count_row, text="Nombre de tas").pack(side="left")
        self.stack_spin = ttk.Spinbox(
            count_row,
            from_=1,
            to=MAX_STACKS,
            width=5,
            textvariable=self.stack_count,
            command=self._sync_rows,
        )
        self.stack_spin.pack(side="left", padx=8)
        self.stack_spin.bind("<FocusOut>", lambda _event: self._sync_rows())
        self.stack_spin.bind("<Return>", lambda _event: self._sync_rows())

        header = ttk.Frame(root)
        header.grid(row=4, column=0, columnspan=3, sticky="ew")
        ttk.Label(header, text="Tas", width=8).pack(side="left")
        ttk.Label(header, text="Copies", width=10).pack(side="left")
        ttk.Label(header, text="Mention").pack(side="left", padx=8)

        list_wrap = ttk.Frame(root)
        list_wrap.grid(row=5, column=0, columnspan=3, sticky="nsew")
        root.rowconfigure(5, weight=1)
        self.canvas = tk.Canvas(list_wrap, highlightthickness=0, height=220)
        scroll = ttk.Scrollbar(list_wrap, orient="vertical", command=self.canvas.yview)
        self.rows_frame = ttk.Frame(self.canvas)
        self.rows_frame.bind(
            "<Configure>",
            lambda _event: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas_window = self.canvas.create_window((0, 0), window=self.rows_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=scroll.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.canvas.bind("<Configure>", self._stretch_rows)
        self.bind_all("<Button-4>", self._wheel)
        self.bind_all("<Button-5>", self._wheel)

        ttk.Label(
            root,
            text="Prévu pour une impression recto-verso : une feuille = deux pages.",
        ).grid(row=6, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self.summary = ttk.Label(root, text="")
        self.summary.grid(row=7, column=0, columnspan=3, sticky="w", pady=(4, 8))

        actions = ttk.Frame(root)
        actions.grid(row=8, column=0, columnspan=3, sticky="ew")
        self.generate_btn = ttk.Button(actions, text="Générer le PDF…", command=self._generate)
        self.generate_btn.pack(side="left")
        self.status = ttk.Label(actions, text="")
        self.status.pack(side="left", padx=12)

    def _stretch_rows(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self.canvas_window, width=event.width)

    def _wheel(self, event: tk.Event) -> None:
        x, y = self.winfo_pointerxy()
        target = self.winfo_containing(x, y)
        if target is None or not str(target).startswith(str(self.canvas)):
            return
        self.canvas.yview_scroll(-1 if event.num == 4 else 1, "units")

    def _choose_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Choisir le PDF",
            filetypes=[("PDF", "*.pdf"), ("Tous les fichiers", "*.*")],
        )
        if not path:
            return
        try:
            pages = source_page_count(path)
        except PdfBuildError as exc:
            messagebox.showerror("PDF inutilisable", str(exc))
            return
        self.source_path = Path(path)
        self.source_pages = pages
        self.file_var.set(str(self.source_path))
        label = "page" if pages == 1 else "pages"
        self.doc_label.configure(text=f"Document : {pages} {label}")
        self._refresh_summary()

    def _current_mode(self) -> Mode:
        return Mode(self.mode.get())

    def _on_mode(self) -> None:
        state = "disabled" if self._current_mode() is Mode.ROTATE else "normal"
        for row in self._rows:
            row["name"].configure(state=state)
        self._refresh_summary()

    def _desired_count(self) -> int | None:
        text = self.stack_count.get().strip()
        if not text.isdigit():
            return None
        count = int(text)
        if not 1 <= count <= MAX_STACKS:
            return None
        return count

    def _sync_rows(self) -> None:
        if self._syncing:
            return
        count = self._desired_count()
        if count is None:
            return
        self._syncing = True
        try:
            previous = [
                (row["copies_var"].get(), row["name_var"].get()) for row in self._rows
            ]
            if count == len(self._rows) and self._rows:
                self._refresh_summary()
                return
            for child in self.rows_frame.winfo_children():
                child.destroy()
            self._rows.clear()
            names_enabled = self._current_mode() is Mode.SEPARATOR
            for index in range(count):
                copies, name = previous[index] if index < len(previous) else ("1", "")
                self._add_row(index + 1, copies, name, names_enabled)
            self._refresh_summary()
        finally:
            self._syncing = False

    def _add_row(self, number: int, copies: str, name: str, names_enabled: bool) -> None:
        frame = ttk.Frame(self.rows_frame)
        frame.pack(fill="x", pady=2)
        ttk.Label(frame, text=str(number), width=8).pack(side="left")
        copies_var = tk.StringVar(value=copies or "1")
        spin = ttk.Spinbox(frame, from_=1, to=9999, width=8, textvariable=copies_var)
        spin.pack(side="left")
        spin.configure(command=lambda: self.after_idle(self._refresh_summary))
        spin.bind("<KeyRelease>", lambda _event: self._refresh_summary())
        name_var = tk.StringVar(value=name)
        entry = ttk.Entry(frame, textvariable=name_var, width=36)
        entry.pack(side="left", padx=8, fill="x", expand=True)
        if not names_enabled:
            entry.configure(state="disabled")
        entry.bind("<KeyRelease>", lambda _event: self._refresh_summary())
        self._rows.append(
            {"copies_var": copies_var, "name_var": name_var, "name": entry}
        )

    def _stacks(self) -> list[Stack]:
        stacks: list[Stack] = []
        use_names = self._current_mode() is Mode.SEPARATOR
        for index, row in enumerate(self._rows, start=1):
            raw = row["copies_var"].get().strip()
            if not raw.isdigit() or int(raw) < 1:
                raise PdfBuildError(f"Le tas {index} doit avoir au moins une copie.")
            name = row["name_var"].get() if use_names else ""
            stacks.append(Stack(copies=int(raw), name=name))
        return stacks

    def _refresh_summary(self) -> None:
        try:
            stacks = self._stacks()
        except PdfBuildError as exc:
            self.summary.configure(text=str(exc))
            return
        copies = sum(stack.copies for stack in stacks)
        copy_word = "copie" if copies == 1 else "copies"
        if self.source_pages is None:
            self.summary.configure(
                text=(
                    f"{len(stacks)} tas, {copies} {copy_word}. "
                    "Choisissez un PDF pour connaître le nombre de pages."
                )
            )
            return
        try:
            pages = output_page_count(self.source_pages, stacks, self._current_mode())
        except PdfBuildError as exc:
            self.summary.configure(text=str(exc))
            return
        page_word = "page" if pages == 1 else "pages"
        self.summary.configure(
            text=f"{len(stacks)} tas, {copies} {copy_word}, {pages} {page_word} en sortie"
        )

    def _generate(self) -> None:
        if self._generating:
            return
        if self.source_path is None:
            messagebox.showerror("Fichier manquant", "Choisissez un PDF à imprimer.")
            return
        try:
            stacks = self._stacks()
        except PdfBuildError as exc:
            messagebox.showerror("Tas invalides", str(exc))
            return
        dest = filedialog.asksaveasfilename(
            title="Enregistrer le PDF",
            defaultextension=".pdf",
            initialfile=f"{self.source_path.stem}_impression.pdf",
            initialdir=str(self.source_path.parent),
            filetypes=[("PDF", "*.pdf")],
        )
        if not dest:
            return
        self._generating = True
        self.generate_btn.configure(state="disabled")
        self.status.configure(text="Génération…")
        thread = threading.Thread(
            target=self._worker,
            args=(self.source_path, stacks, self._current_mode(), dest),
            daemon=True,
        )
        thread.start()

    def _worker(self, source: Path, stacks: list[Stack], mode: Mode, dest: str) -> None:
        try:
            count = build_pdf(source, stacks, mode, dest)
        except PdfBuildError as exc:
            self.after(0, lambda message=str(exc): self._failed(message))
            return
        except Exception as exc:
            self.after(0, lambda message=str(exc): self._failed(f"La génération a échoué : {message}"))
            return
        self.after(0, lambda: self._done(count, dest))

    def _failed(self, message: str) -> None:
        self._generating = False
        self.generate_btn.configure(state="normal")
        self.status.configure(text="")
        messagebox.showerror("Génération impossible", message)

    def _done(self, count: int, dest: str) -> None:
        self._generating = False
        self.generate_btn.configure(state="normal")
        page_word = "page" if count == 1 else "pages"
        self.status.configure(text=f"PDF créé : {count} {page_word}.")
        messagebox.showinfo("PDF créé", f"PDF créé : {count} {page_word}.\n{dest}")


def main() -> None:
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
