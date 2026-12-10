"""Mumy Cleaner - Program kalıntısı temizleyici (arayüz)."""
import ctypes
import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from cleaner import (
    FileCleaner,
    RemnantCleaner,
    create_restore_point,
    empty_recycle_bin,
    get_backup_root,
    is_admin,
    open_path,
    run_uninstaller,
)
from safety import check_path_deletable
from scanner import ProgramScanner, RemnantScanner, folder_size, format_size

APP_DIR = os.path.dirname(os.path.abspath(__file__))


class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")

        self.title("Mumy Cleaner - Program Kalıntısı Temizleyici")
        self.geometry("1200x820")

        self.programs = []
        self.selected_program = None
        self.remnants = []
        self.checked_items = set()
        self.files_to_delete = []
        self.checked_delete_files = set()
        self.busy = False

        self.permanent_var = tk.BooleanVar(value=False)

        self.setup_ui()
        self.refresh_buttons()
        self.load_programs()

    # ------------------------------------------------------------------ Arayüz

    def setup_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.main_frame = ctk.CTkFrame(self)
        self.main_frame.grid(row=0, column=0, sticky="nsew", padx=20, pady=20)
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(
            self.main_frame, text="Mumy Cleaner",
            font=ctk.CTkFont(size=28, weight="bold"),
        ).grid(row=0, column=0, pady=(0, 10))

        # Üst düğmeler
        self.button_frame = ctk.CTkFrame(self.main_frame)
        self.button_frame.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self.button_frame.grid_columnconfigure(0, weight=1)

        main_buttons = ctk.CTkFrame(self.button_frame, fg_color="transparent")
        main_buttons.grid(row=0, column=0, sticky="ew", padx=(10, 5), pady=5)

        self.scan_system_button = ctk.CTkButton(
            main_buttons, text="Tüm Sistemi Tara (tahmine dayalı)",
            command=self.scan_system_wide,
            font=ctk.CTkFont(size=14, weight="bold"), height=40,
            fg_color="#1f538d", hover_color="#14375e",
        )
        self.scan_system_button.pack(side="left", padx=(0, 10), expand=True, fill="x")

        self.empty_recycle_button = ctk.CTkButton(
            main_buttons, text="Geri Dönüşüm Kutusunu Boşalt",
            command=self.empty_recycle_bin_clicked,
            font=ctk.CTkFont(size=14, weight="bold"), height=40,
            fg_color="#27ae60", hover_color="#1e8449",
        )
        self.empty_recycle_button.pack(side="left", expand=True, fill="x")

        nav = ctk.CTkFrame(self.button_frame, fg_color="transparent")
        nav.grid(row=0, column=1, sticky="e", padx=(5, 10))
        ctk.CTkButton(nav, text="← Geri", command=self.go_back, width=80, height=40).pack(side="left", padx=(0, 5))
        ctk.CTkButton(nav, text="İleri →", command=self.go_forward, width=80, height=40).pack(side="left")

        # Seçenekler
        options = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        options.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        options.grid_columnconfigure(0, weight=1)

        self.permanent_check = ctk.CTkCheckBox(
            options,
            text="Kalıcı sil (Geri Dönüşüm Kutusu'nu kullanma - GERİ ALINAMAZ)",
            variable=self.permanent_var,
        )
        self.permanent_check.grid(row=0, column=0, sticky="w", padx=10)

        self.backup_button = ctk.CTkButton(
            options, text="Yedek Klasörünü Aç", command=self.open_backup_folder,
            width=150, fg_color="#566573", hover_color="#34495e",
        )
        self.backup_button.grid(row=0, column=1, padx=5)

        self.restore_button = ctk.CTkButton(
            options, text="Geri Yükleme Noktası Oluştur", command=self.create_restore_point_clicked,
            width=210, fg_color="#566573", hover_color="#34495e",
        )
        self.restore_button.grid(row=0, column=2, padx=(5, 10))

        # Sekmeler
        self.notebook = ttk.Notebook(self.main_frame)
        self.notebook.grid(row=2, column=0, sticky="nsew")

        self.programs_tab = ctk.CTkFrame(self.notebook)
        self.remnants_tab = ctk.CTkFrame(self.notebook)
        self.file_delete_tab = ctk.CTkFrame(self.notebook)
        self.notebook.add(self.programs_tab, text="Yüklü Programlar")
        self.notebook.add(self.remnants_tab, text="Bulunan Kalıntılar")
        self.notebook.add(self.file_delete_tab, text="Dosya Sil")

        self.setup_programs_tab()
        self.setup_remnants_tab()
        self.setup_file_delete_tab()

        # İlerleme çubuğu
        self.progress_frame = ctk.CTkFrame(self.main_frame)
        self.progress_frame.grid(row=4, column=0, sticky="ew", pady=(10, 0))
        self.progress_frame.grid_remove()
        self.progress_frame.grid_columnconfigure(0, weight=1)

        self.progress_label = ctk.CTkLabel(self.progress_frame, text="Çalışıyor...", font=ctk.CTkFont(size=12))
        self.progress_label.grid(row=0, column=0, padx=10, pady=10, sticky="w")
        self.progress_percent_label = ctk.CTkLabel(self.progress_frame, text="%0", font=ctk.CTkFont(size=12))
        self.progress_percent_label.grid(row=0, column=1, padx=10, pady=10)
        self.progress_bar = ctk.CTkProgressBar(self.progress_frame)
        self.progress_bar.grid(row=1, column=0, columnspan=2, sticky="ew", padx=10, pady=(0, 10))
        self.progress_bar.set(0)

    def setup_programs_tab(self):
        self.programs_tab.grid_columnconfigure(0, weight=1)
        self.programs_tab.grid_rowconfigure(0, weight=1)

        frame = ctk.CTkFrame(self.programs_tab)
        frame.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)

        self.search_entry = ctk.CTkEntry(frame, placeholder_text="Program ara (ad ya da yayıncı)...")
        self.search_entry.grid(row=0, column=0, sticky="ew", padx=10, pady=10)
        self.search_entry.bind("<KeyRelease>", lambda _e: self.populate_programs_tree())

        self.programs_tree = ttk.Treeview(frame, columns=("name", "version", "publisher"), show="headings")
        self.programs_tree.heading("name", text="Program Adı")
        self.programs_tree.heading("version", text="Sürüm")
        self.programs_tree.heading("publisher", text="Yayıncı")
        self.programs_tree.column("name", width=400)
        self.programs_tree.column("version", width=100)
        self.programs_tree.column("publisher", width=200)
        self.programs_tree.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        self.programs_tree.bind("<<TreeviewSelect>>", self.on_program_select)

        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=self.programs_tree.yview)
        scrollbar.grid(row=1, column=1, sticky="ns", pady=(0, 10))
        self.programs_tree.configure(yscrollcommand=scrollbar.set)

        buttons = ctk.CTkFrame(frame, fg_color="transparent")
        buttons.grid(row=2, column=0, pady=(0, 10))

        self.scan_button = ctk.CTkButton(buttons, text="Kalıntıları Tara", command=self.scan_remnants)
        self.scan_button.pack(side="left", padx=(0, 10))

        self.clear_cache_button = ctk.CTkButton(
            buttons, text="Önbelleği Boşalt", command=self.clear_program_cache,
            fg_color="#e67e22", hover_color="#d35400",
        )
        self.clear_cache_button.pack(side="left", padx=(0, 10))

        self.force_uninstall_button = ctk.CTkButton(
            buttons, text="Zorla Kaldır", command=self.force_uninstall_program,
            fg_color="#c0392b", hover_color="#96281b",
        )
        self.force_uninstall_button.pack(side="left")

    def setup_remnants_tab(self):
        self.remnants_tab.grid_columnconfigure(0, weight=1)
        self.remnants_tab.grid_rowconfigure(0, weight=1)

        frame = ctk.CTkFrame(self.remnants_tab)
        frame.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(2, weight=1)

        self.remnants_info_label = ctk.CTkLabel(frame, text="Henüz kalıntı taraması yapılmadı.", font=ctk.CTkFont(size=12))
        self.remnants_info_label.grid(row=0, column=0, pady=(10, 0), padx=10, sticky="w")

        ctk.CTkButton(frame, text="Tümünü Seç", command=self.select_all_remnants, width=100).grid(row=0, column=1, pady=(10, 0), padx=10)
        ctk.CTkButton(frame, text="Seçimi Kaldır", command=self.deselect_all_remnants, width=100).grid(row=0, column=2, pady=(10, 0), padx=(0, 10))

        ctk.CTkLabel(
            frame,
            text="Hiçbir öğe baştan seçili değildir. Silmeden önce listeyi kontrol edin. "
                 "Klasör satırına çift tıklayınca Gezgin'de açılır, kayıt defteri satırına çift tıklayınca yolu kopyalanır.",
            font=ctk.CTkFont(size=11), text_color="#e0a030", wraplength=1000, justify="left",
        ).grid(row=1, column=0, columnspan=3, sticky="w", padx=10, pady=(0, 5))

        self.remnants_tree = ttk.Treeview(frame, columns=("selected", "type", "path", "size"), show="headings")
        self.remnants_tree.heading("selected", text="Seç")
        self.remnants_tree.heading("type", text="Tür")
        self.remnants_tree.heading("path", text="Yol/Konum")
        self.remnants_tree.heading("size", text="Boyut")
        self.remnants_tree.column("selected", width=50, anchor="center")
        self.remnants_tree.column("type", width=100)
        self.remnants_tree.column("path", width=560)
        self.remnants_tree.column("size", width=100)
        self.remnants_tree.grid(row=2, column=0, columnspan=3, sticky="nsew", padx=10, pady=(0, 10))
        self.remnants_tree.bind("<Button-1>", self.on_remnant_click)
        self.remnants_tree.bind("<Double-1>", self.on_remnant_double_click)

        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=self.remnants_tree.yview)
        scrollbar.grid(row=2, column=3, sticky="ns", pady=(0, 10))
        self.remnants_tree.configure(yscrollcommand=scrollbar.set)

        self.clean_button = ctk.CTkButton(
            frame, text="Seçilen Kalıntıları Sil", command=self.clean_remnants,
            fg_color="#d63031", hover_color="#b71c1c",
            font=ctk.CTkFont(size=14, weight="bold"), height=40,
        )
        self.clean_button.grid(row=3, column=0, columnspan=3, pady=(0, 10))

    def setup_file_delete_tab(self):
        tab = self.file_delete_tab
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(tab, text="Dosya Silici", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=10, pady=(10, 0))

        control = ctk.CTkFrame(tab, fg_color="transparent")
        control.grid(row=0, column=0, sticky="e", padx=10, pady=(10, 0))
        ctk.CTkButton(control, text="Dosya Ekle", command=self.add_file_to_delete, width=120).pack(side="left", padx=(0, 5))
        ctk.CTkButton(control, text="Klasör Ekle", command=self.add_folder_to_delete, width=120).pack(side="left")

        list_frame = ctk.CTkFrame(tab)
        list_frame.grid(row=1, column=0, sticky="nsew", padx=10, pady=10)
        list_frame.grid_columnconfigure(0, weight=1)
        list_frame.grid_rowconfigure(0, weight=1)

        self.delete_files_tree = ttk.Treeview(list_frame, columns=("selected", "path", "type", "size"), show="headings")
        self.delete_files_tree.heading("selected", text="Seç")
        self.delete_files_tree.heading("path", text="Dosya Yolu")
        self.delete_files_tree.heading("type", text="Tür")
        self.delete_files_tree.heading("size", text="Boyut")
        self.delete_files_tree.column("selected", width=50, anchor="center")
        self.delete_files_tree.column("path", width=560)
        self.delete_files_tree.column("type", width=100)
        self.delete_files_tree.column("size", width=100)
        self.delete_files_tree.grid(row=0, column=0, sticky="nsew")
        self.delete_files_tree.bind("<Button-1>", self.on_delete_file_click)

        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.delete_files_tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.delete_files_tree.configure(yscrollcommand=scrollbar.set)

        buttons = ctk.CTkFrame(tab, fg_color="transparent")
        buttons.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 10))

        ctk.CTkButton(buttons, text="Listeden Çıkar", command=self.remove_selected_from_delete_list,
                      width=120, fg_color="#95a5a6").pack(side="left", padx=(0, 5))
        ctk.CTkButton(buttons, text="Tümünü Seç", command=self.select_all_delete_files, width=120).pack(side="left", padx=(0, 5))
        ctk.CTkButton(buttons, text="Seçimi Kaldır", command=self.deselect_all_delete_files, width=120).pack(side="left", padx=(0, 5))

        self.delete_files_button = ctk.CTkButton(
            buttons, text="Seçilenleri Sil", command=self.delete_selected_files,
            fg_color="#e74c3c", hover_color="#c0392b",
            font=ctk.CTkFont(size=12, weight="bold"), height=40,
        )
        self.delete_files_button.pack(side="left", expand=True, fill="x", padx=(5, 0))

        self.delete_files_info_label = ctk.CTkLabel(tab, text="Henüz dosya eklenmedi.", font=ctk.CTkFont(size=11))
        self.delete_files_info_label.grid(row=3, column=0, sticky="w", padx=10, pady=(0, 10))

    # ------------------------------------------------- Arka plan / düğme durumu

    def refresh_buttons(self):
        idle = not self.busy

        def state(condition):
            return "normal" if (idle and condition) else "disabled"

        has_program = self.selected_program is not None
        self.scan_system_button.configure(state=state(True))
        self.empty_recycle_button.configure(state=state(True))
        self.restore_button.configure(state=state(True))
        self.scan_button.configure(state=state(has_program))
        self.clear_cache_button.configure(state=state(has_program))
        self.force_uninstall_button.configure(state=state(has_program))
        self.clean_button.configure(state=state(bool(self.checked_items)))
        self.delete_files_button.configure(state=state(bool(self.checked_delete_files)))

    def show_progress(self, text):
        self.progress_label.configure(text=text)
        self.progress_bar.set(0)
        self.progress_percent_label.configure(text="%0")
        self.progress_frame.grid()

    def hide_progress(self):
        self.progress_frame.grid_remove()

    def update_progress(self, percentage):
        percentage = max(0, min(100, int(percentage)))
        self.progress_bar.set(percentage / 100)
        self.progress_percent_label.configure(text=f"%{percentage}")

    def _progress_cb(self, percentage):
        """Arka plan thread'inden güvenle çağrılabilir."""
        self.after(0, self.update_progress, percentage)

    def run_bg(self, title, work, done):
        """work() arka planda çalışır; done(sonuç) arayüz thread'inde çağrılır.

        tkinter thread-safe olmadığı için arayüze yalnızca burada, after() ile dokunulur."""
        self.busy = True
        self.show_progress(title)
        self.refresh_buttons()

        def runner():
            result, error = None, None
            try:
                result = work()
            except Exception as e:  # noqa: BLE001
                error = e
            self.after(0, lambda: self._finish_bg(result, error, done))

        threading.Thread(target=runner, daemon=True).start()

    def _finish_bg(self, result, error, done):
        self.busy = False
        self.hide_progress()
        self.refresh_buttons()
        if error is not None:
            messagebox.showerror("Hata", f"İşlem sırasında bir hata oluştu:\n{error}")
            return
        done(result)

    # --------------------------------------------------------------- Programlar

    def load_programs(self):
        def work():
            return ProgramScanner().get_installed_programs()

        def done(programs):
            self.programs = programs
            self.populate_programs_tree()

        self.run_bg("Kurulu programlar okunuyor...", work, done)

    def populate_programs_tree(self):
        text = self.search_entry.get().strip().lower()
        for item in self.programs_tree.get_children():
            self.programs_tree.delete(item)
        for index, program in enumerate(self.programs):
            haystack = f"{program.get('name', '')} {program.get('publisher', '')}".lower()
            if text and text not in haystack:
                continue
            # iid = programs listesindeki sıra (Treeview değerleri sayıya çevirebildiği için ad/sürümle eşleştirmeyiz)
            self.programs_tree.insert("", "end", iid=str(index), values=(
                program.get("name", ""), program.get("version", ""), program.get("publisher", "")))

    def on_program_select(self, _event):
        selected = self.programs_tree.selection()
        self.selected_program = None
        if selected:
            index = int(selected[0])
            if index < len(self.programs):
                self.selected_program = self.programs[index]
        self.refresh_buttons()

    # ------------------------------------------------------------------ Tarama

    def scan_remnants(self):
        program = self.selected_program
        if not program:
            return

        def work():
            scanner = RemnantScanner(program, all_programs=self.programs, progress_callback=self._progress_cb)
            remnants = scanner.scan_all()
            return remnants, scanner.still_installed

        def done(result):
            remnants, still_installed = result
            if still_installed:
                messagebox.showwarning(
                    "Program hâlâ kurulu",
                    f"{program.get('name')} şu anda kurulu görünüyor.\n\n"
                    "Kalıntı taraması yalnızca kaldırılmış programlar içindir. Kurulu bir programın "
                    "klasörü ve kayıt defteri anahtarları kalıntı değil, programın kendisidir; "
                    "silinirse program bozulur.\n\n"
                    "Önce programı kaldırın (kendi kaldırıcısıyla ya da \"Zorla Kaldır\" ile), "
                    "sonra kalıntıları tarayın. Yalnızca önbelleği temizlemek için "
                    "\"Önbelleği Boşalt\" düğmesini kullanabilirsiniz.")
                return
            self.set_remnants(remnants)

        self.run_bg(f"{program.get('name')} için kalıntılar taranıyor...", work, done)

    def scan_system_wide(self):
        if not messagebox.askokcancel(
            "Tüm Sistem Taraması",
            "Bu tarama, hiçbir kurulu programa ait görünmeyen klasör ve kayıt defteri anahtarlarını arar.\n\n"
            "Sonuçlar TAHMİNE dayanır; listede gerekli olan öğeler de olabilir. "
            "Hiçbir şey otomatik seçilmez, silmeden önce her satırı kontrol edin.",
        ):
            return

        def work():
            scanner = RemnantScanner(progress_callback=self._progress_cb)
            return scanner.scan_system_wide()

        self.run_bg("Tüm sistem taranıyor...", work, lambda remnants: self.set_remnants(remnants))

    def set_remnants(self, remnants):
        self.remnants = remnants
        self.checked_items = set()
        self.populate_remnants_tree()
        self.notebook.select(self.remnants_tab)
        if not remnants:
            messagebox.showinfo("Sonuç", "Kalıntı bulunamadı.")

    def populate_remnants_tree(self):
        for item in self.remnants_tree.get_children():
            self.remnants_tree.delete(item)
        for i, remnant in enumerate(self.remnants):
            self.remnants_tree.insert("", "end", iid=str(i), values=(
                "✓" if i in self.checked_items else "☐",
                remnant.get("type", ""), remnant.get("path", ""), remnant.get("size", "")))
        self.update_remnants_info()
        self.refresh_buttons()

    def update_remnants_info(self):
        total = sum(r.get("size_bytes", 0) for r in self.remnants)
        chosen = sum(self.remnants[i].get("size_bytes", 0) for i in self.checked_items if i < len(self.remnants))
        self.remnants_info_label.configure(
            text=f"{len(self.remnants)} öğe bulundu (toplam {format_size(total)}). "
                 f"Seçili: {len(self.checked_items)} öğe, {format_size(chosen)}")

    def on_remnant_click(self, event):
        item = self.remnants_tree.identify_row(event.y)
        column = self.remnants_tree.identify_column(event.x)
        if item and column == "#1":
            index = int(item)
            if index in self.checked_items:
                self.checked_items.remove(index)
            else:
                self.checked_items.add(index)
            self.update_remnant_checkmarks()

    def on_remnant_double_click(self, event):
        item = self.remnants_tree.identify_row(event.y)
        column = self.remnants_tree.identify_column(event.x)
        if not item or column == "#1":
            return
        remnant = self.remnants[int(item)]
        path = remnant.get("path", "")
        if remnant.get("type") == "Kayıt Defteri":
            self.clipboard_clear()
            self.clipboard_append(path)
            self.remnants_info_label.configure(text=f"Kayıt defteri yolu panoya kopyalandı: {path}")
        elif os.path.exists(path):
            open_path(path)

    def update_remnant_checkmarks(self):
        for i in range(len(self.remnants)):
            self.remnants_tree.set(str(i), "selected", "✓" if i in self.checked_items else "☐")
        self.update_remnants_info()
        self.refresh_buttons()

    def select_all_remnants(self):
        self.checked_items = set(range(len(self.remnants)))
        self.update_remnant_checkmarks()

    def deselect_all_remnants(self):
        self.checked_items = set()
        self.update_remnant_checkmarks()

    # -------------------------------------------------------------------- Silme

    def clean_remnants(self):
        indices = sorted(i for i in self.checked_items if i < len(self.remnants))
        if not indices:
            return
        selected = [self.remnants[i] for i in indices]
        registry_count = sum(1 for r in selected if r.get("type") == "Kayıt Defteri")
        file_count = len(selected) - registry_count
        permanent = self.permanent_var.get()
        size = format_size(sum(r.get("size_bytes", 0) for r in selected))

        message = (f"{len(selected)} öğe işlenecek: {file_count} klasör/önbellek, "
                   f"{registry_count} kayıt defteri anahtarı.\nSeçili boyut: {size}\n\n")
        if permanent:
            message += "KALICI SİLME açık: klasörler Geri Dönüşüm Kutusu'na gitmeyecek, geri alınamaz!"
        else:
            message += "Klasörler Geri Dönüşüm Kutusu'na gönderilecek."
        if registry_count:
            message += "\nKayıt defteri anahtarları silinmeden önce .reg dosyasına yedeklenecek."
        message += "\n\nDevam edilsin mi?"
        if not messagebox.askyesno("Onay", message, icon=messagebox.WARNING):
            return

        make_restore_point = False
        if registry_count and is_admin():
            make_restore_point = messagebox.askyesno(
                "Geri Yükleme Noktası",
                "Kayıt defteri silinmeden önce Windows geri yükleme noktası oluşturulsun mu?\n"
                "(Birkaç dakika sürebilir. Sistem Koruması kapalıysa oluşturulamaz.)")

        def work():
            note = ""
            if make_restore_point:
                self.after(0, self.show_progress, "Geri yükleme noktası oluşturuluyor...")
                ok, text = create_restore_point("Mumy Cleaner - temizlik öncesi")
                note = f"Geri yükleme noktası: {text}"
                self.after(0, self.show_progress, "Kalıntılar siliniyor...")
            results = RemnantCleaner(selected, permanent=permanent, progress_callback=self._progress_cb).clean_all()
            results["note"] = note
            return results

        self.run_bg("Kalıntılar siliniyor...", work, self.show_clean_results)

    @staticmethod
    def _summary(title, results):
        text = f"{title}\n\nBaşarılı: {results.get('success', 0)}\nBaşarısız: {results.get('failed', 0)}"
        if results.get("note"):
            text += f"\n{results['note']}"
        if results.get("pending_reboot"):
            text += f"\nYeniden başlatınca silinecek: {len(results['pending_reboot'])}"
        if results.get("backup_dir"):
            text += f"\n\nYedek ve günlük klasörü:\n{results['backup_dir']}"
        errors = results.get("errors", [])
        if errors:
            text += "\n\nHatalar:\n" + "\n".join(errors[:5])
            if len(errors) > 5:
                text += f"\n... ve {len(errors) - 5} hata daha"
        return text

    def show_clean_results(self, results):
        messagebox.showinfo("Sonuç", self._summary("Silme işlemi tamamlandı.", results))
        deleted = set(results.get("deleted_paths", []))
        self.remnants = [r for r in self.remnants if r.get("path") not in deleted]
        self.checked_items = set()
        self.populate_remnants_tree()

    # --------------------------------------------------------------- Önbellek

    def clear_program_cache(self):
        program = self.selected_program
        if not program:
            return
        name = program.get("name", "")
        permanent = self.permanent_var.get()
        if not messagebox.askyesno(
            "Önbellek Boşaltma",
            f"{name} programının önbellek klasörleri (Cache, GPUCache, Code Cache, Temp...) silinecek.\n"
            "Ayarlarınız ve verileriniz silinmez, ancak program ilk açılışta yavaş olabilir.\n\n"
            + ("KALICI silme açık, geri alınamaz!" if permanent else "Klasörler Geri Dönüşüm Kutusu'na gönderilecek.")
            + "\n\nDevam edilsin mi?"):
            return

        def work():
            scanner = RemnantScanner(program, all_programs=self.programs, progress_callback=self._progress_cb)
            items = scanner.scan_cache()
            if not items:
                return {"success": 0, "failed": 0, "errors": [], "note": "Önbellek klasörü bulunamadı."}
            return RemnantCleaner(items, permanent=permanent).clean_all()

        self.run_bg(f"{name} önbelleği boşaltılıyor...", work,
                    lambda r: messagebox.showinfo("Önbellek Sonucu", self._summary("Önbellek işlemi tamamlandı.", r)))

    # ----------------------------------------------------------- Zorla kaldırma

    def force_uninstall_program(self):
        program = self.selected_program
        if not program:
            return
        name = program.get("name", "")
        location = program.get("install_location", "")
        delete_location = bool(location) and os.path.isdir(location) and check_path_deletable(location)[0]
        permanent = self.permanent_var.get()

        message = f"'{name}' kaldırılacak.\n\n1) Programın kendi kaldırıcısı çalıştırılacak (kendi penceresi açılabilir).\n"
        if delete_location:
            message += f"2) Kurulum klasörü silinecek:\n    {location}\n"
        message += "3) Bulunan kalıntılar listelenecek; hangilerinin silineceğini siz seçeceksiniz.\n\n"
        message += "KALICI silme açık!" if permanent else "Klasörler Geri Dönüşüm Kutusu'na gönderilir."
        if not messagebox.askyesno("Zorla Kaldırma", message + "\n\nDevam edilsin mi?", icon=messagebox.WARNING):
            return

        if program.get("scope") == "HKLM" and not is_admin():
            if messagebox.askyesno("Yönetici Yetkisi Gerekli",
                                   "Bu program tüm kullanıcılar için kurulmuş, kaldırmak için yönetici yetkisi gerekebilir.\n"
                                   "Uygulama yönetici olarak yeniden başlatılsın mı?"):
                self.run_as_admin()
            return

        def work():
            self._progress_cb(10)
            uninstall_ok, uninstall_note = run_uninstaller(program)
            self._progress_cb(50)
            folder_note = ""
            if delete_location and os.path.isdir(location):
                result = RemnantCleaner([{"type": "Klasör", "path": location}], permanent=permanent).clean_all()
                folder_note = "Kurulum klasörü silindi." if result["success"] else "Kurulum klasörü silinemedi."
            self._progress_cb(75)
            programs = ProgramScanner().get_installed_programs()
            remnants = RemnantScanner(program, all_programs=programs).scan_all()
            self._progress_cb(100)
            return programs, remnants, uninstall_ok, "\n".join(x for x in (uninstall_note, folder_note) if x)

        def done(result):
            programs, remnants, uninstall_ok, note = result
            self.programs = programs
            self.selected_program = None
            self.populate_programs_tree()
            self.refresh_buttons()
            still = any(p.get("name") == name for p in programs)
            summary = f"{name} için kaldırma işlemi bitti.\n{note}\n\n"
            summary += ("Program hâlâ kurulu programlar listesinde görünüyor." if still
                        else "Program listeden kalktı.")
            if still:
                summary += "\n\nProgram kurulu göründüğü için kalıntı taraması yapılmadı."
            else:
                summary += f"\n\n{len(remnants)} olası kalıntı bulundu; kontrol edip seçerek silebilirsiniz."
            messagebox.showinfo("Kaldırma Sonucu", summary)
            if not still:
                self.set_remnants_quiet(remnants)

        self.run_bg(f"{name} kaldırılıyor...", work, done)

    def set_remnants_quiet(self, remnants):
        self.remnants = remnants
        self.checked_items = set()
        self.populate_remnants_tree()
        self.notebook.select(self.remnants_tab)

    # --------------------------------------------------------- Çöp / Yedek / RP

    def empty_recycle_bin_clicked(self):
        if not messagebox.askyesno("Geri Dönüşüm Kutusu",
                                   "Geri Dönüşüm Kutusu'ndaki TÜM öğeler kalıcı silinecek.\nBu işlem geri alınamaz!"):
            return

        def done(result):
            ok, text = result
            (messagebox.showinfo if ok else messagebox.showwarning)("Geri Dönüşüm Kutusu", text)

        self.run_bg("Geri Dönüşüm Kutusu boşaltılıyor...", empty_recycle_bin, done)

    def open_backup_folder(self):
        root = get_backup_root()
        os.makedirs(root, exist_ok=True)
        open_path(root)

    def create_restore_point_clicked(self):
        if not is_admin():
            if messagebox.askyesno("Yönetici Yetkisi Gerekli",
                                   "Geri yükleme noktası için yönetici yetkisi gerekir.\n"
                                   "Uygulama yönetici olarak yeniden başlatılsın mı?"):
                self.run_as_admin()
            return

        def done(result):
            ok, text = result
            (messagebox.showinfo if ok else messagebox.showwarning)("Geri Yükleme Noktası", text)

        self.run_bg("Geri yükleme noktası oluşturuluyor...",
                    lambda: create_restore_point("Mumy Cleaner - elle oluşturuldu"), done)

    # ----------------------------------------------------------------- Yönetici

    def run_as_admin(self):
        try:
            params = subprocess.list2cmdline([os.path.join(APP_DIR, "main.py")] + sys.argv[1:])
            code = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, APP_DIR, 1)
            if code <= 32:
                raise OSError(f"ShellExecute hata kodu {code}")
            self.destroy()
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Hata", f"Yönetici olarak çalıştırılamadı:\n{e}")

    # --------------------------------------------------------------- Dosya Sil

    def add_file_to_delete(self):
        path = filedialog.askopenfilename(title="Silinecek dosyayı seçin", initialdir=os.path.expanduser("~"))
        if path:
            self._add_to_delete_list(os.path.normpath(path))

    def add_folder_to_delete(self):
        path = filedialog.askdirectory(title="Silinecek klasörü seçin", initialdir=os.path.expanduser("~"))
        if path:
            self._add_to_delete_list(os.path.normpath(path))

    def _add_to_delete_list(self, path):
        ok, reason = check_path_deletable(path)
        if not ok:
            messagebox.showwarning("Eklenemedi", f"Bu yol silinemez ({reason}):\n{path}")
            return
        if path not in self.files_to_delete:
            self.files_to_delete.append(path)
            self.populate_delete_files_tree()

    def remove_selected_from_delete_list(self):
        if not self.checked_delete_files:
            messagebox.showwarning("Uyarı", "Çıkarmak için öğe seçin!")
            return
        self.files_to_delete = [p for i, p in enumerate(self.files_to_delete) if i not in self.checked_delete_files]
        self.checked_delete_files = set()
        self.populate_delete_files_tree()

    @staticmethod
    def _size_of(path):
        try:
            if os.path.isfile(path):
                return os.path.getsize(path)
            if os.path.isdir(path):
                return folder_size(path)
        except OSError:
            pass
        return 0

    def populate_delete_files_tree(self):
        for item in self.delete_files_tree.get_children():
            self.delete_files_tree.delete(item)
        for i, path in enumerate(self.files_to_delete):
            self.delete_files_tree.insert("", "end", iid=str(i), values=(
                "✓" if i in self.checked_delete_files else "☐", path,
                "Klasör" if os.path.isdir(path) else "Dosya", format_size(self._size_of(path))))
        self.update_delete_info()
        self.refresh_buttons()

    def update_delete_info(self):
        if not self.files_to_delete:
            self.delete_files_info_label.configure(text="Henüz dosya eklenmedi.")
            return
        chosen = sum(self._size_of(self.files_to_delete[i]) for i in self.checked_delete_files
                     if i < len(self.files_to_delete))
        self.delete_files_info_label.configure(
            text=f"Toplam {len(self.files_to_delete)} öğe ({len(self.checked_delete_files)} seçili, {format_size(chosen)})")

    def on_delete_file_click(self, event):
        item = self.delete_files_tree.identify_row(event.y)
        column = self.delete_files_tree.identify_column(event.x)
        if item and column == "#1":
            index = int(item)
            if index in self.checked_delete_files:
                self.checked_delete_files.remove(index)
            else:
                self.checked_delete_files.add(index)
            for i in range(len(self.files_to_delete)):
                self.delete_files_tree.set(str(i), "selected", "✓" if i in self.checked_delete_files else "☐")
            self.update_delete_info()
            self.refresh_buttons()

    def select_all_delete_files(self):
        self.checked_delete_files = set(range(len(self.files_to_delete)))
        self.populate_delete_files_tree()

    def deselect_all_delete_files(self):
        self.checked_delete_files = set()
        self.populate_delete_files_tree()

    def delete_selected_files(self):
        indices = sorted(i for i in self.checked_delete_files if i < len(self.files_to_delete))
        if not indices:
            messagebox.showwarning("Uyarı", "Silmek için öğe seçin!")
            return
        selected = [self.files_to_delete[i] for i in indices]
        permanent = self.permanent_var.get()
        size = format_size(sum(self._size_of(p) for p in selected))
        message = f"{len(selected)} dosya/klasör silinecek ({size}).\n\n"
        message += "KALICI silme açık, geri alınamaz!" if permanent else "Öğeler Geri Dönüşüm Kutusu'na gönderilecek."
        if is_admin():
            message += "\nKilitli öğeler zorla silinmeye çalışılacak (zorla silme kalıcıdır)."
        if not messagebox.askyesno("Onay", message + "\n\nDevam edilsin mi?", icon=messagebox.WARNING):
            return

        admin = is_admin()

        def work():
            return FileCleaner(selected, permanent=permanent, progress_callback=self._progress_cb).delete_all(force_locked=admin)

        def done(results):
            messagebox.showinfo("Silme Sonucu", self._summary("Dosya silme işlemi tamamlandı.", results))
            deleted = set(results.get("deleted_paths", []))
            self.files_to_delete = [p for p in self.files_to_delete if p not in deleted]
            self.checked_delete_files = set()
            self.populate_delete_files_tree()
            if results.get("locked_files") and not admin:
                if messagebox.askyesno("Yönetici Yetkisi",
                                       f"{len(results['locked_files'])} öğe silinemedi (kilitli ya da yetki gerekli).\n"
                                       "Yönetici olarak yeniden başlatıp zorla silmeyi denemek ister misiniz?"):
                    self.run_as_admin()

        self.run_bg("Dosyalar siliniyor...", work, done)

    # ------------------------------------------------------------------- Gezinme

    def go_back(self):
        index = self.notebook.index(self.notebook.select())
        if index > 0:
            self.notebook.select(index - 1)

    def go_forward(self):
        index = self.notebook.index(self.notebook.select())
        if index < self.notebook.index("end") - 1:
            self.notebook.select(index + 1)


def main():
    if sys.platform != "win32":
        print("Mumy Cleaner yalnızca Windows'ta çalışır.")
        sys.exit(1)
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
