import customtkinter as ctk
from tkinter import messagebox
import json
import datetime
import threading
import multiprocessing
from main import start_booking_process, fetch_slots
import os

# 设置外观
ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

class CourtSelectorRow(ctk.CTkFrame):
    def __init__(self, master, time_options, time_groups, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.time_groups = time_groups
        
        # 时间选择
        self.time_menu = ctk.CTkOptionMenu(
            self, 
            values=["选择时间"] + time_options, 
            command=self.on_time_change,
            width=140
        )
        self.time_menu.pack(side="left", padx=5)
        
        # 场地选择
        self.court_menu = ctk.CTkOptionMenu(
            self, 
            values=["先选时间"], 
            width=200,
            state="disabled"
        )
        self.court_menu.pack(side="left", padx=5)
        
    def on_time_change(self, choice):
        if choice == "选择时间":
            self.court_menu.configure(values=["先选时间"], state="disabled")
            self.court_menu.set("先选时间")
        else:
            courts = self.time_groups[choice]
            court_names = [c['name'] for c in courts]
            self.court_menu.configure(values=court_names, state="normal")
            self.court_menu.set(court_names[0])
            
    def update_options(self, time_options, time_groups):
        self.time_groups = time_groups
        self.time_menu.configure(values=["选择时间"] + time_options)
        self.time_menu.set("选择时间")
        self.court_menu.configure(values=["先选时间"], state="disabled")
        self.court_menu.set("先选时间")

    def get_selected_id(self):
        t = self.time_menu.get()
        c_name = self.court_menu.get()
        if t == "选择时间" or c_name == "先选时间":
            return None
        
        # 在选定的时间组里找对应的 ID
        for court in self.time_groups[t]:
            if court['name'] == c_name:
                return court['id']
        return None

    def set_state(self, state):
        self.time_menu.configure(state=state)
        # 如果是启用，只有在时间已选的情况下才启用场地菜单
        if state == "normal" and self.time_menu.get() != "选择时间":
            self.court_menu.configure(state="normal")
        else:
            self.court_menu.configure(state=state)

class AutoBadmintonGUI(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("自动抢球场脚本 - 12:00 准时开抢")
        self.geometry("900x700")

        # 状态变量
        self.is_running = False
        self.processes = []
        self.log_queue = multiprocessing.Queue()
        self.time_groups = {}
        self.time_options = []
        self.current_config = {}

        self.setup_ui()
        self.load_config() # 加载已保存的配置
        self.update_clock()
        self.check_queue()

    def load_config(self):
        if os.path.exists("config.json"):
            try:
                with open("config.json", "r", encoding="utf-8") as f:
                    self.current_config = json.load(f)
                    self.student_id_entry.insert(0, self.current_config.get("student_id", ""))
                    self.token_entry.insert(0, self.current_config.get("token", ""))
                    
                    update_time = self.current_config.get("token_update_time", "未知")
                    self.token_info_label.configure(text=f"更新时间: {update_time}")
            except:
                pass
        
        # 无论是否有配置，日期都默认为当天
        self.date_entry.delete(0, "end")
        self.date_entry.insert(0, datetime.datetime.now().strftime("%Y-%m-%d"))

    def save_config(self):
        new_student_id = self.student_id_entry.get().strip()
        new_token = self.token_entry.get().strip()
        new_date = self.date_entry.get().strip()
        
        # 如果 token 发生变化，更新时间
        update_time = self.current_config.get("token_update_time", "未知")
        if new_token != self.current_config.get("token"):
            update_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self.token_info_label.configure(text=f"更新时间: {update_time}")

        config = {
            "student_id": new_student_id,
            "token": new_token,
            "date": new_date,
            "token_update_time": update_time
        }
        self.current_config = config
        try:
            with open("config.json", "w", encoding="utf-8") as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
        except:
            pass

    def do_fetch_slots(self):
        token = self.token_entry.get().strip()
        date = self.date_entry.get().strip()
        
        if not token or not date:
            messagebox.showwarning("提示", "请输入 Token 和 预约日期")
            return
            
        self.save_config() # 确保在获取场地前保存配置，以便触发更新时间逻辑
        self.fetch_btn.configure(state="disabled", text="获取中...")
        
        def run():
            courts = fetch_slots(date, token)
            if not courts:
                self.after(0, lambda: messagebox.showerror("错误", f"获取场地失败！\n请检查：\n1. Token 是否过期\n2. 预约日期 {date} 是否正确\n3. 该日期是否已有排期"))
                self.after(0, lambda: self.fetch_btn.configure(state="normal", text="获取当日场地(必须先获取!)", text_color="red"))
                return
            
            # 分组
            time_groups = {}
            for c in courts:
                # 再次确认字段是否存在，防止异常
                start = c.get('startTime', '未知')
                end = c.get('endTime', '未知')
                t_range = f"{start}-{end}"
                if t_range not in time_groups:
                    time_groups[t_range] = []
                time_groups[t_range].append(c)
            
            time_options = sorted(time_groups.keys())
            
            # 更新 UI
            def update_ui():
                self.time_groups = time_groups
                self.time_options = time_options
                for row in self.slot_a_rows + self.slot_b_rows:
                    row.update_options(time_options, time_groups)
                self.fetch_btn.configure(state="normal", text="获取当日场地(已获取，可刷新)")
                self.log(f"成功获取 {len(courts)} 个场地信息。")
                
            self.after(0, update_ui)
            
        threading.Thread(target=run, daemon=True).start()

    def setup_ui(self):
        # 顶部：时钟和倒计时
        self.top_frame = ctk.CTkFrame(self)
        self.top_frame.pack(pady=10, padx=20, fill="x")

        self.clock_label = ctk.CTkLabel(self.top_frame, text="当前时间: 00:00:00", font=("Arial", 20, "bold"))
        self.clock_label.pack(side="left", padx=20)

        self.countdown_label = ctk.CTkLabel(self.top_frame, text="距离 12:00 倒计时: --:--:--", font=("Arial", 20, "bold"), text_color="orange")
        self.countdown_label.pack(side="right", padx=20)

        # 中间：参数输入
        self.config_frame = ctk.CTkFrame(self)
        self.config_frame.pack(pady=10, padx=20, fill="x")

        ctk.CTkLabel(self.config_frame, text="学号:").grid(row=0, column=0, padx=(10, 2), pady=10, sticky="e")
        self.student_id_entry = ctk.CTkEntry(self.config_frame, width=200)
        self.student_id_entry.grid(row=0, column=1, padx=(2, 10), pady=10, sticky="w")

        ctk.CTkLabel(self.config_frame, text="Token:").grid(row=0, column=2, padx=(10, 2), pady=10, sticky="e")
        self.token_frame = ctk.CTkFrame(self.config_frame, fg_color="transparent")
        self.token_frame.grid(row=0, column=3, padx=(2, 10), pady=10, sticky="w")
        
        # (隔日需重新抓取)：加上括号，字号10，不加粗，放在文本框前
        self.token_warning_label = ctk.CTkLabel(self.token_frame, text="(隔日需重新抓取)", font=("Arial", 10), text_color="red")
        self.token_warning_label.pack(side="left", padx=(0, 2))

        self.token_entry = ctk.CTkEntry(self.token_frame, width=300)
        self.token_entry.pack(side="left")
        
        self.token_info_label = ctk.CTkLabel(self.token_frame, text="更新时间: 未知", font=("Arial", 11), text_color="gray")
        self.token_info_label.pack(side="left", padx=5)

        ctk.CTkLabel(self.config_frame, text="预约日期:").grid(row=1, column=0, padx=(10, 2), pady=10, sticky="e")
        self.date_entry = ctk.CTkEntry(self.config_frame, width=200)
        self.date_entry.grid(row=1, column=1, padx=(2, 10), pady=10, sticky="w")
        
        # 使用 YYYY-MM-DD 格式
        default_date = datetime.datetime.now().strftime("%Y-%m-%d")
        self.date_entry.insert(0, default_date)

        # 获取场地按钮
        self.fetch_btn = ctk.CTkButton(self.config_frame, text="获取当日场地（必须先获取）", command=self.do_fetch_slots, fg_color="blue",text_color="red")
        self.fetch_btn.grid(row=1, column=3, padx=10, pady=10, sticky="w")
        
        # 日期格式提示：放在日期输入框下方
        ctk.CTkLabel(self.config_frame, text="(格式: YYYY-MM-DD)", font=("Arial", 10), text_color="gray").grid(row=2, column=1, padx=2, pady=(0, 5), sticky="nw")

        # 抢场槽位
        self.slots_frame = ctk.CTkFrame(self)
        self.slots_frame.pack(pady=10, padx=20, fill="both", expand=True)

        # Slot A
        self.slot_a_frame = ctk.CTkFrame(self.slots_frame)
        self.slot_a_frame.pack(side="left", padx=10, pady=10, fill="both", expand=True)
        ctk.CTkLabel(self.slot_a_frame, text="抢场槽位 A", font=("Arial", 14, "bold")).pack(pady=5)
        self.slot_a_rows = []
        for i in range(6):
            row = CourtSelectorRow(self.slot_a_frame, self.time_options, self.time_groups)
            row.pack(pady=2, padx=10)
            self.slot_a_rows.append(row)

        # Slot B
        self.slot_b_frame = ctk.CTkFrame(self.slots_frame)
        self.slot_b_frame.pack(side="right", padx=10, pady=10, fill="both", expand=True)
        ctk.CTkLabel(self.slot_b_frame, text="抢场槽位 B", font=("Arial", 14, "bold")).pack(pady=5)
        self.slot_b_rows = []
        for i in range(6):
            row = CourtSelectorRow(self.slot_b_frame, self.time_options, self.time_groups)
            row.pack(pady=2, padx=10)
            self.slot_b_rows.append(row)

        # 底部：控制按钮和日志
        self.bottom_frame = ctk.CTkFrame(self)
        self.bottom_frame.pack(pady=10, padx=20, fill="both", expand=True)

        self.btn_frame = ctk.CTkFrame(self.bottom_frame)
        self.btn_frame.pack(pady=5)

        self.start_btn = ctk.CTkButton(self.btn_frame, text="开始自动化抢场等候", command=self.start_booking, fg_color="green", hover_color="darkgreen")
        self.start_btn.pack(side="left", padx=10)

        self.debug_btn = ctk.CTkButton(self.btn_frame, text="直接提交（调试）", command=self.do_debug_submit, fg_color="orange", hover_color="darkorange")
        self.debug_btn.pack(side="left", padx=10)

        self.cancel_btn = ctk.CTkButton(self.btn_frame, text="取消抢场", command=self.cancel_booking, fg_color="red", hover_color="darkred", state="disabled")
        self.cancel_btn.pack(side="left", padx=10)

        self.log_text = ctk.CTkTextbox(self.bottom_frame, height=150)
        self.log_text.pack(pady=10, padx=10, fill="both", expand=True)
        self.log_text.insert("0.0", "系统就绪。请填写参数并选择场地。\n")

    def update_clock(self):
        now = datetime.datetime.now()
        self.clock_label.configure(text=f"当前时间: {now.strftime('%H:%M:%S')}")

        target = now.replace(hour=12, minute=0, second=0, microsecond=0)
        if now < target:
            diff = target - now
            hours, remainder = divmod(diff.seconds, 3600)
            minutes, seconds = divmod(remainder, 60)
            self.countdown_label.configure(text=f"距离 12:00 倒计时: {hours:02d}:{minutes:02d}:{seconds:02d}")
        else:
            self.countdown_label.configure(text="今日抢场已开始或已结束", text_color="gray")

        self.after(1000, self.update_clock)

    def do_debug_submit(self):
        student_id = self.student_id_entry.get().strip()
        token = self.token_entry.get().strip()
        date_str = self.date_entry.get().strip()

        if not student_id or not token or not date_str:
            messagebox.showwarning("提示", "请输入学号、Token 和 预约日期")
            return

        self.save_config() # 保存配置以更新 Token 时间
        
        # 获取所有选中的场地 ID
        selected_ids = []
        for row in self.slot_a_rows + self.slot_b_rows:
            sid = row.get_selected_id()
            if sid:
                selected_ids.append(sid)

        if not selected_ids:
            messagebox.showwarning("提示", "请先选择至少一个场地进行调试提交")
            return

        self.log(f"--- 调试顺序提交开始 (共 {len(selected_ids)} 个场) ---")
        self.debug_btn.configure(state="disabled", text="调试中...")

        from main import book_court
        def run_debug():
            # 1. 尝试 A 槽
            slot_a_ids = [row.get_selected_id() for row in self.slot_a_rows if row.get_selected_id() is not None]
            if slot_a_ids:
                self.log("开始调试 [槽位 A]...")
                for sid in slot_a_ids:
                    success, msg = book_court(sid, date_str, student_id, token, self.log_queue, slot_name="调试-A")
                    if success: break
            
            # 2. 尝试 B 槽
            slot_b_ids = [row.get_selected_id() for row in self.slot_b_rows if row.get_selected_id() is not None]
            if slot_b_ids:
                self.log("开始调试 [槽位 B]...")
                for sid in slot_b_ids:
                    success, msg = book_court(sid, date_str, student_id, token, self.log_queue, slot_name="调试-B")
                    if success: break
            
            self.after(0, lambda: self.debug_btn.configure(state="normal", text="直接提交（调试）"))
            self.after(0, lambda: self.log("--- 调试顺序提交结束 ---"))

        threading.Thread(target=run_debug, daemon=True).start()

    def start_booking(self):
        student_id = self.student_id_entry.get().strip()
        token = self.token_entry.get().strip()
        date_str = self.date_entry.get().strip()

        if not student_id or not token or not date_str:
            messagebox.showwarning("提示", "请输入学号、Token 和 预约日期")
            return
        
        self.save_config() # 保存配置

        # 获取选中的场地 ID
        slot_a_ids = [row.get_selected_id() for row in self.slot_a_rows if row.get_selected_id() is not None]
        slot_b_ids = [row.get_selected_id() for row in self.slot_b_rows if row.get_selected_id() is not None]

        if not slot_a_ids and not slot_b_ids:
            messagebox.showwarning("提示", "请至少在一个槽位选择一个场地")
            return

        self.is_running = True
        self.start_btn.configure(state="disabled", text="正在运行...", fg_color="gray")
        self.cancel_btn.configure(state="normal")
        
        # 禁用输入框和下拉框
        self.toggle_inputs("disabled")

        # 启动进程 (单线程顺序执行)
        p = multiprocessing.Process(target=start_booking_process, args=(
            date_str, student_id, token, slot_a_ids, slot_b_ids, self.log_queue
        ))
        p.daemon = True
        p.start()
        self.processes = [p]

        self.log(f"自动化抢场任务已启动，目标日期: {date_str} (顺序抢场模式)。")
        self.animate_button(0)

    def animate_button(self, count):
        if not self.is_running:
            return
        
        spin_chars = ["|", "/", "-", "\\"]
        self.start_btn.configure(text=f"正在运行 {spin_chars[count % 4]}")
        self.after(200, lambda: self.animate_button(count + 1))

    def cancel_booking(self):
        for p in self.processes:
            if p.is_alive():
                p.terminate()
        self.processes = []
        self.is_running = False
        self.start_btn.configure(state="normal", text="开始自动化抢场等候", fg_color="green")
        self.cancel_btn.configure(state="disabled")
        self.toggle_inputs("normal")
        self.log("抢场任务已取消。")

    def toggle_inputs(self, state):
        self.student_id_entry.configure(state=state)
        self.token_entry.configure(state=state)
        self.date_entry.configure(state=state)
        self.fetch_btn.configure(state=state)
        self.debug_btn.configure(state=state)
        for row in self.slot_a_rows + self.slot_b_rows:
            row.set_state(state)

    def log(self, msg):
        self.log_text.insert("end", f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {msg}\n")
        self.log_text.see("end")

    def check_queue(self):
        try:
            while not self.log_queue.empty():
                msg = self.log_queue.get_nowait()
                self.log(msg)
        except:
            pass
        
        # 检查进程状态
        if self.is_running:
            any_alive = any(p.is_alive() for p in self.processes)
            if not any_alive:
                self.is_running = False
                self.start_btn.configure(state="normal", text="开始自动化抢场等候", fg_color="green")
                self.cancel_btn.configure(state="disabled")
                self.toggle_inputs("normal")
                self.log("所有抢场进程已结束。")
                self.processes = []
                
        self.after(100, self.check_queue)

if __name__ == "__main__":
    # Windows 下使用 multiprocessing 必须在 __main__ 下
    multiprocessing.freeze_support()
    app = AutoBadmintonGUI()
    app.mainloop()
