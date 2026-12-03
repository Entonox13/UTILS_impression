"""Fenêtre de préparation d'un PDF d'impression en piles."""

from __future__ import annotations

import threading
import tkinter as tk
from dataclasses import dataclass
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


# Largeurs fixes des trois premières colonnes, en pixels. La mention prend le reste.
_PILE_COLUMNS = (
    (56, (0, 8)),
    (88, (0, 8)),
    (320, (0, 8)),
    (0, (0, 0)),
)


@dataclass
class _Source:
    path: Path
    pages: int


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Préparation d'impression")
        self.minsize(820, 540)
        self.geometry("920x620")

        self.sources: list[_Source] = []
        self._rows: list[dict] = []
        self._syncing = False
        self._generating = False

        self.mode = tk.StringVar(value=Mode.SEPARATOR.value)
        self.stack_count = tk.StringVar(value="1")

        self._build()
        self._sync_rows()

    def _build(self) -> None:
        root = ttk.Frame(self, padding=12)
        root.pack(fill="both", expand=True)
        root.columnconfigure(0, weight=1)

        docs = ttk.LabelFrame(root, text="Documents", padding=8)
        docs.grid(row=0, column=0, sticky="ew")
        docs.columnconfigure(0, weight=1)
        buttons = ttk.Frame(docs)
        buttons.grid(row=0, column=0, sticky="w")
        ttk.Button(buttons, text="Ajouter des PDF…", command=self._add_files).pack(side="left")
        ttk.Button(buttons, text="Retirer", command=self._remove_file).pack(side="left", padx=(8, 0))
        self.source_list = tk.Listbox(docs, height=4, exportselection=False)
        self.source_list.grid(row=1, column=0, sticky="ew", pady=(8, 0))

        mode_frame = ttk.LabelFrame(root, text="Mode de séparation", padding=8)
        mode_frame.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        for label, mode in (
            ("Séparation A4", Mode.SEPARATOR_A4),
            ("Séparation A3", Mode.SEPARATOR_A3),
            ("Selon la première page", Mode.SEPARATOR),
            ("Retournement 180°", Mode.ROTATE),
        ):
            ttk.Radiobutton(
                mode_frame,
                text=label,
                value=mode.value,
                variable=self.mode,
                command=self._on_mode,
            ).pack(anchor="w")

        count_row = ttk.Frame(root)
        count_row.grid(row=2, column=0, sticky="w", pady=8)
        ttk.Label(count_row, text="Nombre de piles").pack(side="left")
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
        header.grid(row=3, column=0, sticky="ew")
        self._configure_pile_columns(header)
        for column, text in enumerate(("Pile", "Copies", "Fichier", "Mention")):
            ttk.Label(header, text=text).grid(
                row=0, column=column, sticky="w", padx=_PILE_COLUMNS[column][1]
            )

        list_wrap = ttk.Frame(root)
        list_wrap.grid(row=4, column=0, sticky="nsew")
        root.rowconfigure(4, weight=1)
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
            text="Prévu pour une impression recto-verso : une feuille = deux pages. Sur l'imprimante, choisir recto-verso.",
        ).grid(row=5, column=0, sticky="w", pady=(8, 0))
        self.summary = ttk.Label(root, text="")
        self.summary.grid(row=6, column=0, sticky="w", pady=(4, 8))

        actions = ttk.Frame(root)
        actions.grid(row=7, column=0, sticky="ew")
        self.generate_btn = ttk.Button(actions, text="Générer le PDF…", command=self._generate)
        self.generate_btn.pack(side="left")
        self.status = ttk.Label(actions, text="")
        self.status.pack(side="left", padx=12)
        ttk.Button(actions, text="Quitter", command=self.destroy).pack(side="right")

    def _configure_pile_columns(self, frame: ttk.Frame) -> None:
        for index, (minsize, _pad) in enumerate(_PILE_COLUMNS):
            frame.columnconfigure(index, minsize=minsize, weight=1 if index == 3 else 0)

    def _stretch_rows(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self.canvas_window, width=event.width)

    def _wheel(self, event: tk.Event) -> None:
        x, y = self.winfo_pointerxy()
        target = self.winfo_containing(x, y)
        if target is None or not str(target).startswith(str(self.canvas)):
            return
        self.canvas.yview_scroll(-1 if event.num == 4 else 1, "units")

    def _add_files(self) -> None:
        chosen = filedialog.askopenfilenames(
            title="Ajouter des PDF",
            filetypes=[("PDF", "*.pdf"), ("Tous les fichiers", "*.*")],
        )
        if not chosen:
            return
        known = {item.path.resolve() for item in self.sources}
        errors: list[str] = []
        for raw in chosen:
            path = Path(raw)
            try:
                resolved = path.resolve()
            except OSError:
                resolved = path
            if resolved in known:
                continue
            try:
                pages = source_page_count(path)
            except PdfBuildError as exc:
                errors.append(f"{path.name} : {exc}")
                continue
            self.sources.append(_Source(path=path, pages=pages))
            known.add(resolved)
        self._refresh_sources()
        if errors:
            messagebox.showerror("PDF inutilisable", "\n".join(errors))

    def _remove_file(self) -> None:
        selection = self.source_list.curselection()
        if not selection:
            self.status.configure(text="Sélectionnez un document à retirer.")
            return
        del self.sources[selection[0]]
        self.status.configure(text="")
        self._refresh_sources()

    def _source_label(self, source: _Source) -> str:
        same_name = sum(item.path.name == source.path.name for item in self.sources)
        leaf = source.path.name
        if same_name > 1:
            leaf = f"{source.path.parent.name}/{source.path.name}"
        page_word = "page" if source.pages == 1 else "pages"
        return f"{leaf} ({source.pages} {page_word})"

    def _label_for_path(self, path: Path | None) -> str:
        if path is None:
            return ""
        for source in self.sources:
            if source.path == path:
                return self._source_label(source)
        return ""

    def _path_for_label(self, label: str) -> Path | None:
        for source in self.sources:
            if self._source_label(source) == label:
                return source.path
        return None

    def _refresh_sources(self) -> None:
        self.source_list.delete(0, "end")
        for source in self.sources:
            page_word = "page" if source.pages == 1 else "pages"
            self.source_list.insert("end", f"{source.path.name} — {source.pages} {page_word}")
        labels = [self._source_label(source) for source in self.sources]
        fallback = self.sources[0].path if self.sources else None
        known = {source.path for source in self.sources}
        for row in self._rows:
            row["source"]["values"] = labels
            if row["source_path"] not in known:
                row["source_path"] = fallback
            row["source_var"].set(self._label_for_path(row["source_path"]))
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
                (row["copies_var"].get(), row["name_var"].get(), row["source_path"])
                for row in self._rows
            ]
            if count == len(self._rows) and self._rows:
                self._refresh_summary()
                return
            for child in self.rows_frame.winfo_children():
                child.destroy()
            self._rows.clear()
            names_enabled = self._current_mode() is not Mode.ROTATE
            default_source = self.sources[0].path if self.sources else None
            for index in range(count):
                if index < len(previous):
                    copies, name, source_path = previous[index]
                else:
                    copies, name = "1", ""
                    source_path = previous[-1][2] if previous else default_source
                self._add_row(index + 1, copies, name, source_path, names_enabled)
            self._refresh_summary()
        finally:
            self._syncing = False

    def _add_row(
        self,
        number: int,
        copies: str,
        name: str,
        source_path: Path | None,
        names_enabled: bool,
    ) -> None:
        frame = ttk.Frame(self.rows_frame)
        frame.pack(fill="x", pady=2)
        self._configure_pile_columns(frame)
        ttk.Label(frame, text=str(number)).grid(
            row=0, column=0, sticky="w", padx=_PILE_COLUMNS[0][1]
        )
        copies_var = tk.StringVar(value=copies or "1")
        spin = ttk.Spinbox(frame, from_=1, to=9999, width=6, textvariable=copies_var)
        spin.grid(row=0, column=1, sticky="w", padx=_PILE_COLUMNS[1][1])
        spin.configure(command=lambda: self.after_idle(self._refresh_summary))
        spin.bind("<KeyRelease>", lambda _event: self._refresh_summary())
        source_var = tk.StringVar(value=self._label_for_path(source_path))
        combo = ttk.Combobox(
            frame,
            textvariable=source_var,
            state="readonly",
            width=1,
            values=[self._source_label(source) for source in self.sources],
        )
        combo.grid(row=0, column=2, sticky="ew", padx=_PILE_COLUMNS[2][1])
        name_var = tk.StringVar(value=name)
        entry = ttk.Entry(frame, textvariable=name_var)
        entry.grid(row=0, column=3, sticky="ew", padx=_PILE_COLUMNS[3][1])
        if not names_enabled:
            entry.configure(state="disabled")
        entry.bind("<KeyRelease>", lambda _event: self._refresh_summary())
        row = {
            "copies_var": copies_var,
            "name_var": name_var,
            "name": entry,
            "source_var": source_var,
            "source": combo,
            "source_path": source_path,
        }
        combo.bind("<<ComboboxSelected>>", lambda _event, current=row: self._choose_row_source(current))
        self._rows.append(row)

    def _choose_row_source(self, row: dict) -> None:
        row["source_path"] = self._path_for_label(row["source_var"].get())
        self._refresh_summary()

    def _source_for(self, path: Path | None) -> _Source | None:
        if path is None:
            return None
        for source in self.sources:
            if source.path == path:
                return source
        return None

    def _stacks(self) -> list[Stack]:
        stacks: list[Stack] = []
        use_names = self._current_mode() is not Mode.ROTATE
        for index, row in enumerate(self._rows, start=1):
            raw = row["copies_var"].get().strip()
            if not raw.isdigit() or int(raw) < 1:
                raise PdfBuildError(f"La pile {index} doit avoir au moins une copie.")
            source = self._source_for(row["source_path"])
            if source is None:
                raise PdfBuildError(f"La pile {index} n'a pas de fichier.")
            name = row["name_var"].get() if use_names else ""
            stacks.append(
                Stack(copies=int(raw), pages=source.pages, name=name, source=source.path)
            )
        return stacks

    def _refresh_summary(self) -> None:
        if not self.sources:
            self.summary.configure(text="Ajoutez au moins un PDF.")
            return
        try:
            stacks = self._stacks()
        except PdfBuildError as exc:
            self.summary.configure(text=str(exc))
            return
        copies = sum(stack.copies for stack in stacks)
        copy_word = "copie" if copies == 1 else "copies"
        try:
            pages = output_page_count(stacks, self._current_mode())
        except PdfBuildError as exc:
            self.summary.configure(text=str(exc))
            return
        page_word = "page" if pages == 1 else "pages"
        pile_word = "pile" if len(stacks) == 1 else "piles"
        self.summary.configure(
            text=f"{len(stacks)} {pile_word}, {copies} {copy_word}, {pages} {page_word} en sortie"
        )

    def _suggested_name(self, stacks: list[Stack]) -> tuple[str, str]:
        sources = []
        for stack in stacks:
            if stack.source is not None and stack.source not in sources:
                sources.append(stack.source)
        folder = str(sources[0].parent) if sources else str(Path.home())
        if len(self.sources) > 1:
            return "impression.pdf", folder
        if sources:
            return f"{sources[0].stem}_impression.pdf", folder
        return "impression.pdf", folder

    def _generate(self) -> None:
        if self._generating:
            return
        if not self.sources:
            messagebox.showerror("Fichier manquant", "Ajoutez au moins un PDF.")
            return
        try:
            stacks = self._stacks()
        except PdfBuildError as exc:
            messagebox.showerror("Piles invalides", str(exc))
            return
        initialfile, initialdir = self._suggested_name(stacks)
        dest = filedialog.asksaveasfilename(
            title="Enregistrer le PDF",
            defaultextension=".pdf",
            initialfile=initialfile,
            initialdir=initialdir,
            filetypes=[("PDF", "*.pdf")],
        )
        if not dest:
            return
        self._generating = True
        self.generate_btn.configure(state="disabled")
        self.status.configure(text="Génération…")
        thread = threading.Thread(
            target=self._worker,
            args=(stacks, self._current_mode(), dest),
            daemon=True,
        )
        thread.start()

    def _worker(self, stacks: list[Stack], mode: Mode, dest: str) -> None:
        try:
            count = build_pdf(stacks, mode, dest)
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
