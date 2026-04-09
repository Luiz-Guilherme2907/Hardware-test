import os
import time
import platform
import multiprocessing
from datetime import datetime

import customtkinter as ctk
import tkinter as tk
import tkinter.messagebox as messagebox
from tkinter import filedialog
from PIL import Image
import psutil

# Importação segura do GPUtil
try:
    import GPUtil
except ImportError:
    GPUtil = None

# Configuração da aparência moderna (Nex 2.0 - Clean Mode)
ctk.set_appearance_mode("Light")  
NEX_BLUE = "#00A3FF" # Azul vibrante Nex
NEX_BLUE_HOVER = "#0080CC" # Azul mais escuro para hover
BG_LIGHT = "#F4F7F6" # Cinza bem claro / Off-white para o fundo respiro
CARD_BG = "#FFFFFF"  # Branco para os cards e sidebar
TEXT_MAIN = "#1A1A1A" # Texto principal escuro
TEXT_SUB = "#555555" # Texto secundário
TEXT_LIGHT = "#FFFFFF" # Texto em botões

def cpu_stress_worker(q=None):
    """Função alvo para o Teste de Stress da CPU"""
    end_time = time.time() + 5
    while time.time() < end_time:
        pass # loop infinito estressa a CPU
    if q is not None:
        q.put(("CPU", True, "OK (Carga Máxima)"))

def ram_stress_worker(q=None):
    """Função alvo para o Teste de Stress de RAM"""
    end_time = time.time() + 5
    dummy_data = [] # Lista para acumular memória
    try:
        while time.time() < end_time:
            # Aloca ~10MB de dados por iteração
            dummy_data.append(' ' * (10**7))
            time.sleep(0.01)
        res = (True, "OK (Alocação Estável)")
    except MemoryError:
        res = (False, "Falha (Estouro de Memória)")
    except Exception as e:
        res = (False, f"Erro: {str(e)}")
    # Mantém os dados na lista até o final dos 5s
    time.sleep(max(0.0, end_time - time.time()))
    if q is not None:
        q.put(("RAM", res[0], res[1]))

def ssd_stress_worker(q=None):
    """Função alvo para o Teste de Stress de SSD"""
    end_time = time.time() + 5
    test_file = "stress_test_file.tmp"
    data = os.urandom(1024 * 1024 * 50) # 50 MB bloco aleatório por gravação
    
    write_times = []
    read_times = []
    
    while time.time() < end_time:
        try:
            t0 = time.time()
            with open(test_file, "wb") as f:
                f.write(data) # Escrita intensa
            t1 = time.time()
            write_speed = 50.0 / (t1 - t0)
            write_times.append(write_speed)
            
            t2 = time.time()
            with open(test_file, "rb") as f:
                _ = f.read()  # Leitura intensa
            t3 = time.time()
            read_speed = 50.0 / (t3 - t2)
            read_times.append(read_speed)
        except Exception as e:
            if q is not None: q.put(("SSD", False, f"Erro I/O: {str(e)}"))
            return
            
    if os.path.exists(test_file):
        try:
            os.remove(test_file)
        except:
            pass
            
    if write_times and read_times:
        avg_w = sum(write_times) / len(write_times)
        avg_r = sum(read_times) / len(read_times)
        if avg_w < 50 or avg_r < 50:
            msg = f"Lentidão (W:{avg_w:.0f}MB/s R:{avg_r:.0f}MB/s)"
            if q: q.put(("SSD", False, msg))
        else:
            msg = f"OK (W:{avg_w:.0f}MB/s R:{avg_r:.0f}MB/s)"
            if q: q.put(("SSD", True, msg))
    else:
        if q: q.put(("SSD", False, "Falha no teste"))

class HardwareDiagnosticTool(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Sistema de Diagnóstico Nex")
        self.geometry("900x580")
        self.minsize(800, 500)
        self.resizable(True, True)
        self.config(bg=BG_LIGHT)
        
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        
        # Fila para logs de testes de stress
        self.q = multiprocessing.Queue()
        self.check_queue()
        
        # Variáveis da Webcam
        self.cap = None
        self.webcam_running = False
        
        # ==================== SIDEBAR (Navegação) ====================
        self.sidebar_frame = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color=CARD_BG)
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew")
        self.sidebar_frame.grid_rowconfigure(5, weight=1)
        
        self.logo_label = ctk.CTkLabel(self.sidebar_frame, text="Nex Diagnostico", 
                                       font=ctk.CTkFont(size=24, weight="bold"), text_color=NEX_BLUE)
        self.logo_label.grid(row=0, column=0, padx=20, pady=(20, 20))
        
        btn_kwargs = {
            "corner_radius": 20, 
            "fg_color": NEX_BLUE, 
            "hover_color": NEX_BLUE_HOVER,
            "text_color": TEXT_LIGHT,
            "font": ctk.CTkFont(size=15, weight="bold"), 
            "height": 45
        }
        
        self.btn_dashboard = ctk.CTkButton(self.sidebar_frame, text="Diagnóstico", command=self.show_dashboard, **btn_kwargs)
        self.btn_dashboard.grid(row=1, column=0, padx=20, pady=10, sticky="ew")
        
        self.btn_screen = ctk.CTkButton(self.sidebar_frame, text="Teste de Tela", command=self.show_screen_test, **btn_kwargs)
        self.btn_screen.grid(row=2, column=0, padx=20, pady=10, sticky="ew")
        
        self.btn_peripherals = ctk.CTkButton(self.sidebar_frame, text="Periféricos", command=self.show_peripherals, **btn_kwargs)
        self.btn_peripherals.grid(row=3, column=0, padx=20, pady=10, sticky="ew")
        
        self.btn_report = ctk.CTkButton(self.sidebar_frame, text="Gerar Relatório", command=self.generate_report, 
                                        corner_radius=20, fg_color="#2FA572", hover_color="#106A43", 
                                        text_color=TEXT_LIGHT, font=ctk.CTkFont(size=14, weight="bold"), height=45)
        self.btn_report.grid(row=4, column=0, padx=20, pady=10, sticky="ew")
        
        self.lbl_credits = ctk.CTkLabel(self.sidebar_frame, text="Desenvolvido por:\nLuiz Guilherme Modler", 
                                        font=ctk.CTkFont(size=12, weight="bold"), text_color=TEXT_SUB)
        self.lbl_credits.grid(row=5, column=0, padx=20, pady=20, sticky="s")
        
        # ==================== MAIN FRAME ====================
        self.main_frame = ctk.CTkFrame(self, corner_radius=0, fg_color=BG_LIGHT)
        self.main_frame.grid(row=0, column=1, padx=20, pady=15, sticky="nsew")
        self.main_frame.grid_rowconfigure(0, weight=1)
        self.main_frame.grid_columnconfigure(0, weight=1)
        
        # Dicionário de abas
        self.frames = {}
        
        self.create_dashboard_frame()
        self.create_screen_frame()
        self.create_peripherals_frame()
        
        # Iniciar na página principal
        self.show_dashboard()
        self.update_hardware_info()

    def show_frame(self, frame_name):
        for f in self.frames.values():
            f.grid_forget()
        self.frames[frame_name].grid(row=0, column=0, sticky="nsew")
        
        if frame_name != "peripherals" and self.webcam_running:
            self.stop_webcam()

    def show_dashboard(self):
        self.show_frame("dashboard")

    def show_screen_test(self):
        self.show_frame("screen")

    def show_peripherals(self):
        self.show_frame("peripherals")
        
    # ==================== ABA 1: DIAGNÓSTICO EM TEMPO REAL ====================
    def create_dashboard_frame(self):
        frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.frames["dashboard"] = frame
        frame.grid_columnconfigure((0, 1, 2), weight=1)
        
        # Título Grande (Big Title)
        title = ctk.CTkLabel(frame, text="Visão Geral do Sistema", font=ctk.CTkFont(size=30, weight="bold"), text_color=TEXT_MAIN)
        title.grid(row=0, column=0, columnspan=3, pady=(0, 10), sticky="w")
        
        card_kwargs = {"corner_radius": 15, "fg_color": CARD_BG}
        
        # --- Bloco: CPU ---
        cpu_frame = ctk.CTkFrame(frame, **card_kwargs)
        cpu_frame.grid(row=1, column=0, padx=(0, 10), pady=5, sticky="nsew")
        self.lbl_cpu = ctk.CTkLabel(cpu_frame, text="🖥️ Processador", font=ctk.CTkFont(size=16, weight="bold"), text_color=TEXT_MAIN)
        self.lbl_cpu.pack(pady=(12, 5))
        self.val_cpu = ctk.CTkLabel(cpu_frame, text="0%", font=ctk.CTkFont(size=14), text_color=TEXT_SUB)
        self.val_cpu.pack()
        self.bar_cpu = ctk.CTkProgressBar(cpu_frame, height=10, corner_radius=5)
        self.bar_cpu.pack(pady=(10, 15), padx=20, fill="x")
        self.bar_cpu.set(0)
        
        # --- Bloco: RAM ---
        ram_frame = ctk.CTkFrame(frame, **card_kwargs)
        ram_frame.grid(row=1, column=1, padx=10, pady=5, sticky="nsew")
        self.lbl_ram = ctk.CTkLabel(ram_frame, text="🧠 Memória RAM", font=ctk.CTkFont(size=16, weight="bold"), text_color=TEXT_MAIN)
        self.lbl_ram.pack(pady=(12, 5))
        self.val_ram = ctk.CTkLabel(ram_frame, text="0%", font=ctk.CTkFont(size=14), text_color=TEXT_SUB)
        self.val_ram.pack()
        self.bar_ram = ctk.CTkProgressBar(ram_frame, height=10, corner_radius=5)
        self.bar_ram.pack(pady=(10, 15), padx=20, fill="x")
        self.bar_ram.set(0)
        
        # --- Bloco: Uso de Disco ---
        disk_frame = ctk.CTkFrame(frame, **card_kwargs)
        disk_frame.grid(row=1, column=2, padx=(10, 0), pady=5, sticky="nsew")
        self.lbl_disk = ctk.CTkLabel(disk_frame, text="💽 Armazenamento", font=ctk.CTkFont(size=16, weight="bold"), text_color=TEXT_MAIN)
        self.lbl_disk.pack(pady=(12, 5))
        self.val_disk = ctk.CTkLabel(disk_frame, text="0%", font=ctk.CTkFont(size=14), text_color=TEXT_SUB)
        self.val_disk.pack()
        self.bar_disk = ctk.CTkProgressBar(disk_frame, height=10, corner_radius=5)
        self.bar_disk.pack(pady=(10, 15), padx=20, fill="x")
        self.bar_disk.set(0)
        
        # --- PAINEL DE INFORMAÇÕES ESTÁTICAS E TESTE ---
        info_frame = ctk.CTkFrame(frame, **card_kwargs)
        info_frame.grid(row=2, column=0, columnspan=3, pady=(10, 0), sticky="nsew")
        info_frame.grid_columnconfigure(0, weight=1)
        
        ram_info = psutil.virtual_memory()
        ram_total_gb = ram_info.total // (1024**3)
        disk_info = psutil.disk_usage(os.path.abspath(os.sep))
        disk_total_gb = disk_info.total // (1024**3)
        
        gpu_name = "Não Detectada"
        if GPUtil:
            try:
                gpus = GPUtil.getGPUs()
                if gpus:
                    gpu_name = gpus[0].name
            except:
                pass
                
        info_text = (
            f"Processador: {platform.processor()}\n"
            f"Cores: {psutil.cpu_count(logical=False)} Físicos / {psutil.cpu_count(logical=True)} Lógicos\n"
            f"Memória Total: {ram_total_gb} GB\n"
            f"Placa de Vídeo: {gpu_name}\n"
            f"Capacidade Disco Principal: {disk_total_gb} GB"
        )
        
        self.lbl_static_info = ctk.CTkLabel(info_frame, text=info_text, font=ctk.CTkFont(size=14), 
                                            justify="left", text_color=TEXT_SUB, wraplength=500)
        self.lbl_static_info.grid(row=0, column=0, padx=20, pady=15, sticky="w")
        
        # Frame de Botões de Stress
        btn_frame = ctk.CTkFrame(info_frame, fg_color="transparent")
        btn_frame.grid(row=0, column=1, padx=20, pady=15, sticky="e")
        
        # Botão Stress CPU
        self.btn_stress_cpu = ctk.CTkButton(btn_frame, text="⚡ Iniciar Teste de CPU", 
                                        fg_color=NEX_BLUE, hover_color=NEX_BLUE_HOVER, corner_radius=15,
                                        command=self.start_stress_cpu, height=35, width=200, 
                                        font=ctk.CTkFont(size=13, weight="bold"), text_color=TEXT_LIGHT)
        self.btn_stress_cpu.pack(pady=(0, 8))
        
        # Botão Stress RAM
        self.btn_stress_ram = ctk.CTkButton(btn_frame, text="🧠 Iniciar Teste de RAM", 
                                        fg_color=NEX_BLUE, hover_color=NEX_BLUE_HOVER, corner_radius=15,
                                        command=self.start_stress_ram, height=35, width=200, 
                                        font=ctk.CTkFont(size=13, weight="bold"), text_color=TEXT_LIGHT)
        self.btn_stress_ram.pack(pady=8)
        
        # Botão Stress SSD
        self.btn_stress_ssd = ctk.CTkButton(btn_frame, text="💽 Iniciar Teste de SSD", 
                                        fg_color=NEX_BLUE, hover_color=NEX_BLUE_HOVER, corner_radius=15,
                                        command=self.start_stress_ssd, height=35, width=200, 
                                        font=ctk.CTkFont(size=13, weight="bold"), text_color=TEXT_LIGHT)
        self.btn_stress_ssd.pack(pady=(8, 0))
        
        # --- TABELA DE RESULTADOS ---
        self.results_frame = ctk.CTkFrame(frame, **card_kwargs)
        self.results_frame.grid(row=3, column=0, columnspan=3, pady=(10, 0), sticky="nsew")
        self.results_frame.grid_columnconfigure((0, 1, 2), weight=1)
        
        # Titulo da tabela
        ctk.CTkLabel(self.results_frame, text="Resultados dos Testes de Carga", 
                     font=ctk.CTkFont(size=16, weight="bold"), text_color=TEXT_MAIN).grid(row=0, column=0, columnspan=3, pady=8)
        
        # Cabeçalhos
        ctk.CTkLabel(self.results_frame, text="Componente", font=ctk.CTkFont(size=13, weight="bold"), text_color=TEXT_SUB).grid(row=1, column=0, pady=(0,2))
        ctk.CTkLabel(self.results_frame, text="Status", font=ctk.CTkFont(size=13, weight="bold"), text_color=TEXT_SUB).grid(row=1, column=1, pady=(0,2))
        ctk.CTkLabel(self.results_frame, text="Observação", font=ctk.CTkFont(size=13, weight="bold"), text_color=TEXT_SUB).grid(row=1, column=2, pady=(0,2))
        
        self.result_labels = {}
        for i, comp in enumerate(["CPU", "RAM", "SSD"]):
            lbl_comp = ctk.CTkLabel(self.results_frame, text=comp, font=ctk.CTkFont(size=14), text_color=TEXT_MAIN)
            lbl_comp.grid(row=i+2, column=0, pady=2)
            
            lbl_status = ctk.CTkLabel(self.results_frame, text="-", font=ctk.CTkFont(size=14, weight="bold"), text_color=TEXT_SUB)
            lbl_status.grid(row=i+2, column=1, pady=2)
            
            lbl_obs = ctk.CTkLabel(self.results_frame, text="Aguardando teste...", font=ctk.CTkFont(size=13), text_color=TEXT_SUB)
            lbl_obs.grid(row=i+2, column=2, pady=2)
            
            self.result_labels[comp] = {"status": lbl_status, "obs": lbl_obs}

    def start_stress_cpu(self):
        self.btn_stress_cpu.configure(state="disabled", text="Estressando CPU (5s)...", fg_color="#FFA500")
        self.result_labels["CPU"]["status"].configure(text="⏳ Em andamento...", text_color="#FFA500")
        self.result_labels["CPU"]["obs"].configure(text="Testando estabilidade...")
        
        for i in range(psutil.cpu_count(logical=True) or 2):
            q_arg = self.q if i == 0 else None
            p = multiprocessing.Process(target=cpu_stress_worker, args=(q_arg,))
            p.daemon = True
            p.start()
        
        self.after(5500, lambda: self.btn_stress_cpu.configure(state="normal", text="⚡ Iniciar Teste de CPU", fg_color=NEX_BLUE))

    def start_stress_ram(self):
        self.btn_stress_ram.configure(state="disabled", text="Alocando RAM (5s)...", fg_color="#FFA500")
        self.result_labels["RAM"]["status"].configure(text="⏳ Em andamento...", text_color="#FFA500")
        self.result_labels["RAM"]["obs"].configure(text="Testando retenção de dados...")
        
        p = multiprocessing.Process(target=ram_stress_worker, args=(self.q,))
        p.daemon = True
        p.start()
        
        self.after(5500, lambda: self.btn_stress_ram.configure(state="normal", text="🧠 Iniciar Teste de RAM", fg_color=NEX_BLUE))
        
    def start_stress_ssd(self):
        self.btn_stress_ssd.configure(state="disabled", text="Lendo/Escrevendo (5s)...", fg_color="#FFA500")
        self.result_labels["SSD"]["status"].configure(text="⏳ Em andamento...", text_color="#FFA500")
        self.result_labels["SSD"]["obs"].configure(text="Escrita/Leitura intensa...")
        
        p = multiprocessing.Process(target=ssd_stress_worker, args=(self.q,))
        p.daemon = True
        p.start()
        
        self.after(5500, lambda: self.btn_stress_ssd.configure(state="normal", text="💽 Iniciar Teste de SSD", fg_color=NEX_BLUE))
        
    def check_queue(self):
        try:
            while not self.q.empty():
                comp, success, msg = self.q.get_nowait()
                self.update_result_table(comp, success, msg)
        except:
            pass
        self.after(500, self.check_queue)
        
    def update_result_table(self, comp, success, msg):
        if not hasattr(self, 'result_labels') or comp not in self.result_labels: return
        status_text = "✅ Aprovado" if success else "❌ Reprovado"
        status_color = "#2FA572" if success else "#E74C3C" 
        
        self.result_labels[comp]["status"].configure(text=status_text, text_color=status_color)
        self.result_labels[comp]["obs"].configure(text=msg)

    def get_color_for_percent(self, percent):
        if percent < 70:
            return "#2FA572" # Verde
        elif percent <= 90:
            return "#FFA500" # Amarelo
        else:
            return "#E74C3C" # Vermelho mais suave

    def update_hardware_info(self):
        # --- CPU ---
        cpu_usage = psutil.cpu_percent()
        self.val_cpu.configure(text=f"{cpu_usage}%")
        self.bar_cpu.set(cpu_usage / 100)
        self.bar_cpu.configure(progress_color=self.get_color_for_percent(cpu_usage))
        
        # --- RAM ---
        ram_info = psutil.virtual_memory()
        self.val_ram.configure(text=f"{ram_info.percent}%")
        self.bar_ram.set(ram_info.percent / 100)
        self.bar_ram.configure(progress_color=self.get_color_for_percent(ram_info.percent))
        
        # --- DISCO ---
        disk_info = psutil.disk_usage(os.path.abspath(os.sep))
        self.val_disk.configure(text=f"{disk_info.percent}%")
        self.bar_disk.set(disk_info.percent / 100)
        self.bar_disk.configure(progress_color=self.get_color_for_percent(disk_info.percent))
        
        self.after(1000, self.update_hardware_info)

    # ==================== ABA 2: TESTE DE TELA ====================
    def create_screen_frame(self):
        frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.frames["screen"] = frame
        
        title = ctk.CTkLabel(frame, text="Teste de Tela (Dead Pixels)", font=ctk.CTkFont(size=36, weight="bold"), text_color=TEXT_MAIN)
        title.pack(pady=(0, 20), anchor="w")
        
        card = ctk.CTkFrame(frame, corner_radius=15, fg_color=CARD_BG)
        card.pack(fill="both", expand=True, pady=(0, 0))

        desc = ctk.CTkLabel(card, text=(
            "O teste iniciará em tela cheia na cor branca.\n\n"
            "🖱️ Clique com o mouse para ciclar as cores:\n"
            "(Branco > Preto > Vermelho > Verde > Azul)\n\n"
            "Isso ajuda a identificar 'dead pixels' no seu monitor.\n\n"
            "⌨️ Pressione 'ESC' para sair."
        ), font=ctk.CTkFont(size=16), justify="center", text_color=TEXT_SUB)
        desc.pack(pady=40)
        
        btn_start = ctk.CTkButton(card, text="Iniciar Ciclo de Cores", font=ctk.CTkFont(size=16, weight="bold"),
                                  command=self.run_screen_test, width=250, height=50, corner_radius=25, 
                                  fg_color=NEX_BLUE, hover_color=NEX_BLUE_HOVER, text_color=TEXT_LIGHT)
        btn_start.pack(pady=20)

    def run_screen_test(self):
        test_win = tk.Toplevel(self)
        test_win.attributes("-fullscreen", True)
        test_win.configure(cursor="none")
        
        colors = ["white", "black", "red", "green", "blue"]
        color_index = [0]
        
        def change_color(event):
            color_index[0] += 1
            if color_index[0] < len(colors):
                test_win.config(bg=colors[color_index[0]])
            else:
                test_win.destroy()
                
        test_win.config(bg=colors[0])
        test_win.bind("<Button-1>", change_color)
        test_win.bind("<Escape>", lambda e: test_win.destroy())
        test_win.focus_force()

    # ==================== ABA 3: PERIFÉRICOS ====================
    def create_peripherals_frame(self):
        frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.frames["peripherals"] = frame
        frame.grid_columnconfigure((0, 1), weight=1)
        
        title = ctk.CTkLabel(frame, text="Teste de Periféricos", font=ctk.CTkFont(size=36, weight="bold"), text_color=TEXT_MAIN)
        title.grid(row=0, column=0, columnspan=2, pady=(0, 20), sticky="w")
        
        # --- Teclado ---
        key_frame = ctk.CTkFrame(frame, corner_radius=15, fg_color=CARD_BG)
        key_frame.grid(row=1, column=0, padx=(0, 10), pady=0, sticky="nsew")
        ctk.CTkLabel(key_frame, text="⌨️ Teclado", font=ctk.CTkFont(size=20, weight="bold"), text_color=TEXT_MAIN).pack(pady=(25, 10))
        
        self.key_display = ctk.CTkLabel(key_frame, text="PRESSIONE ALGO", 
                                        font=ctk.CTkFont(size=22, weight="bold"), text_color=NEX_BLUE)
        self.key_display.pack(pady=50, expand=True)
        
        self.bind("<Key>", self.on_key_press)
        
        # --- Webcam ---
        cam_frame = ctk.CTkFrame(frame, corner_radius=15, fg_color=CARD_BG)
        cam_frame.grid(row=1, column=1, padx=(10, 0), pady=0, sticky="nsew")
        ctk.CTkLabel(cam_frame, text="📷 Câmera", font=ctk.CTkFont(size=20, weight="bold"), text_color=TEXT_MAIN).pack(pady=(25, 10))
        
        self.cam_label = ctk.CTkLabel(cam_frame, text="Desligada", width=320, height=240, 
                                      fg_color=BG_LIGHT, corner_radius=10, text_color=TEXT_SUB, font=ctk.CTkFont(size=14))
        self.cam_label.pack(pady=10)
        
        self.btn_cam = ctk.CTkButton(cam_frame, text="Ligar Webcam", command=self.toggle_webcam,
                                     corner_radius=20, font=ctk.CTkFont(size=15, weight="bold"), height=45,
                                     fg_color=NEX_BLUE, hover_color=NEX_BLUE_HOVER, text_color=TEXT_LIGHT)
        self.btn_cam.pack(pady=20)

    def on_key_press(self, event):
        if self.frames["peripherals"].winfo_ismapped():
            self.key_display.configure(text=f"Tecla:\n[{event.keysym.upper()}]")

    def toggle_webcam(self):
        import cv2
        if not self.webcam_running:
            self.cap = cv2.VideoCapture(0)
            if self.cap is None or not self.cap.isOpened():  # pyre-ignore
                self.cam_label.configure(text="❌ Não encontrada")
                return
            
            self.webcam_running = True
            self.btn_cam.configure(text="Desligar Webcam", fg_color="#E74C3C", hover_color="#C0392B")
            self.update_webcam()
        else:
            self.stop_webcam()

    def update_webcam(self):
        import cv2
        if self.webcam_running and self.cap is not None and self.cap.isOpened():  # pyre-ignore
            ret, frame = self.cap.read()  # pyre-ignore
            if ret and frame is not None:
                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                frame = cv2.flip(frame, 1)
                img = Image.fromarray(frame)
                imgtk = ctk.CTkImage(light_image=img, dark_image=img, size=(320, 240))
                
                self.cam_label.configure(image=imgtk, text="")
                self.cam_label.image = imgtk  
            
            self.after(30, self.update_webcam)

    def stop_webcam(self):
        self.webcam_running = False
        if self.cap is not None:
            self.cap.release()  # pyre-ignore
            self.cap = None
        self.cam_label.configure(image="", text="Desligada")
        self.btn_cam.configure(text="Ligar Webcam", fg_color=NEX_BLUE, hover_color=NEX_BLUE_HOVER)

    # ==================== ABA 4: RELATÓRIO ====================
    def generate_report(self):
        default_name = f"Relatorio_Hardware_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        
        filename = filedialog.asksaveasfilename(
            defaultextension=".txt",
            initialfile=default_name,
            title="Salvar Relatório de Hardware",
            filetypes=[("Arquivo de Texto (*.txt)", "*.txt"), ("Todos os Arquivos", "*.*")]
        )
        
        if not filename:
            return  # Usuário cancelou o diálogo
            
        try:
            with open(filename, "w", encoding="utf-8") as f:
                f.write("="*60 + "\n")
                f.write(" " * 15 + "RELATÓRIO DE DIAGNÓSTICO NEX" + "\n")
                f.write("="*60 + "\n\n")
                f.write(f"Gerado em: {datetime.now().strftime('%d/%m/%Y às %H:%M:%S')}\n\n")
                f.write("--- SISTEMA ---\n")
                f.write(f"SO: {platform.system()} {platform.release()} (Arquitetura: {platform.architecture()[0]})\n\n")
                f.write("--- PROCESSADOR (CPU) ---\n")
                f.write(f"Modelo: {platform.processor()}\n")
                f.write(f"Núcleos Lógicos: {psutil.cpu_count(logical=True)} / Físicos: {psutil.cpu_count(logical=False)}\n")
                f.write(f"Uso Atual: {psutil.cpu_percent()}%\n\n")
                f.write("--- MEMÓRIA RAM ---\n")
                ram = psutil.virtual_memory()
                f.write(f"Total: {ram.total // (1024**3)} GB\n")
                f.write(f"Em Uso: {ram.percent}% ({ram.used // (1024**3)} GB livres)\n\n")
                f.write("--- ARMAZENAMENTO (C:) ---\n")
                disk = psutil.disk_usage('C:')
                f.write(f"Capacidade: {disk.total // (1024**3)} GB\n")
                f.write(f"Espaço Livre: {disk.free // (1024**3)} GB\n\n")
                f.write("--- PLACA DE VÍDEO (GPU) ---\n")
                if GPUtil:
                    try:
                        gpus = GPUtil.getGPUs()
                        if gpus:
                            for i, g in enumerate(gpus):
                                f.write(f"GPU {i+1}: {g.name}\n")
                                f.write(f" -> Temperatura: {g.temperature}°C\n")
                                f.write(f" -> Memória Total: {g.memoryTotal} MB\n")
                        else:
                            f.write("Nenhuma GPU dedicada detectada. (Uso de GPU Integrada ou Genérica)\n")
                    except Exception as e:
                        f.write(f"Erro ao obter dados detalhados da placa de vídeo: {e}\n")
                else:
                    f.write("Biblioteca GPUtil não instalada. Impossível ler GPU em tempo real.\n")
                
                f.write("\n--- BATERIA ---\n")
                bat = psutil.sensors_battery()
                if bat:
                    status_bat = 'Conectado na tomada' if bat.power_plugged else 'Fora da tomada'
                    f.write(f"Saúde / Carga Estimada: {bat.percent}% ({status_bat})\n")
                else:
                    f.write("Bateria não encontrada. (Dispositivo Desktop ou Drivers ausentes)\n")
                f.write("\n" + "="*60 + "\n")
                
            messagebox.showinfo("Sucesso", f"Relatório salvo em:\n{os.path.abspath(filename)}")
        except Exception as e:
            messagebox.showerror("Erro", f"Problema ao gerar relatório:\n{str(e)}")

if __name__ == "__main__":
    multiprocessing.freeze_support()
    app = HardwareDiagnosticTool()
    app.mainloop()