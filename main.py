from datetime import datetime
import math
import random
import re
import tkinter as tk
from tkinter import messagebox, ttk


class SmartParkingSystem:

  def __init__(self, root):
    self.root = root
    self.root.title("智慧停車場管理系統")
    self.root.geometry("680x600")

    # 停車場設定與狀態
    self.total_slots = 50
    # 格式: { "比對用車牌(去除-與空白)": ("顯示用車牌", 進場時間 datetime) }
    self.parking_lot = {}
    self.hourly_rate = 40  # 每小時費率 (元)
    self.free_seconds = 60  # 免費時間：停車 1 分鐘內離場不收費

    self.create_widgets()
    self.update_status()
    self.refresh_durations()  # 啟動每秒自動更新

  def create_widgets(self):
    # 1. 頂部狀態看板區
    status_frame = tk.LabelFrame(
        self.root, text=" 停車場即時看板 ", font=("Arial", 12, "bold"), padx=10, pady=10
    )
    status_frame.pack(fill="x", padx=15, pady=10)

    self.lbl_total = tk.Label(
        status_frame, text=f"總車位: {self.total_slots}", font=("Arial", 11)
    )
    self.lbl_total.grid(row=0, column=0, padx=25)

    self.lbl_current = tk.Label(
        status_frame, text="場內車輛: 0", font=("Arial", 11), fg="orange"
    )
    self.lbl_current.grid(row=0, column=1, padx=25)

    self.lbl_available = tk.Label(
        status_frame,
        text=f"剩餘車位: {self.total_slots}",
        font=("Arial", 11),
        fg="green",
    )
    self.lbl_available.grid(row=0, column=2, padx=25)

    # 2. 中間控制與輸入區
    control_frame = tk.LabelFrame(
        self.root, text=" 操作控制台 ", font=("Arial", 12, "bold"), padx=10, pady=10
    )
    control_frame.pack(fill="x", padx=15, pady=5)

    tk.Label(
        control_frame, text="車牌號碼：", font=("Arial", 11)
    ).grid(row=0, column=0, sticky="w", pady=5)
    self.entry_plate = tk.Entry(control_frame, font=("Arial", 12), width=18)
    self.entry_plate.grid(row=0, column=1, padx=5, pady=5)

    btn_random = tk.Button(
        control_frame,
        text="隨機產生車牌",
        command=self.generate_random_plate,
        bg="#9C27B0",
        fg="white",
        font=("Arial", 10),
    )
    btn_random.grid(row=0, column=2, padx=5, pady=5)

    btn_entry = tk.Button(
        control_frame,
        text="模擬進場",
        command=self.car_entry,
        bg="#4CAF50",
        fg="white",
        font=("Arial", 11, "bold"),
        width=10,
    )
    btn_entry.grid(row=1, column=0, columnspan=2, pady=10, sticky="w")

    btn_exit = tk.Button(
        control_frame,
        text="模擬離場計費",
        command=self.car_exit,
        bg="#F44336",
        fg="white",
        font=("Arial", 11, "bold"),
        width=10,
    )
    btn_exit.grid(row=1, column=1, columnspan=2, pady=10, sticky="e")

    # 發票選項：紙本 / 手機載具 / 統一編號
    invoice_frame = tk.Frame(control_frame)
    invoice_frame.grid(row=2, column=0, columnspan=3, sticky="w", pady=5)
    tk.Label(invoice_frame, text="發票：", font=("Arial", 11)).pack(side="left")

    self.invoice_type = tk.StringVar(value="paper")
    for text, value in (("紙本", "paper"), ("手機載具", "carrier"), ("統一編號", "tax_id")):
      tk.Radiobutton(
          invoice_frame,
          text=text,
          variable=self.invoice_type,
          value=value,
          font=("Arial", 10),
          command=self.on_invoice_type_change,
      ).pack(side="left")

    self.entry_invoice = tk.Entry(invoice_frame, font=("Arial", 11), width=14)
    self.entry_invoice.pack(side="left", padx=5)
    self.lbl_invoice_hint = tk.Label(
        invoice_frame, text="", font=("Arial", 9), fg="gray"
    )
    self.lbl_invoice_hint.pack(side="left")
    self.on_invoice_type_change()

    # 3. 底部場內車輛清單區
    list_frame = tk.LabelFrame(
        self.root, text=" 目前場內車輛清單 ", font=("Arial", 12, "bold"), padx=10, pady=10
    )
    list_frame.pack(fill="both", expand=True, padx=15, pady=10)

    # 建立 Treeview 表格
    columns = ("plate", "entry_time", "duration", "fee")
    self.tree = ttk.Treeview(
        list_frame, columns=columns, show="headings", height=6
    )
    self.tree.heading("plate", text="車牌號碼")
    self.tree.heading("entry_time", text="進場時間")
    self.tree.heading("duration", text="已停放時間")
    self.tree.heading("fee", text="目前費用")
    self.tree.column("plate", width=110, anchor="center")
    self.tree.column("entry_time", width=170, anchor="center")
    self.tree.column("duration", width=150, anchor="center")
    self.tree.column("fee", width=90, anchor="center")
    self.tree.pack(fill="both", expand=True, side="left")

    scrollbar = ttk.Scrollbar(
        list_frame, orient="vertical", command=self.tree.yview
    )
    scrollbar.pack(fill="y", side="right")
    self.tree.configure(yscrollcommand=scrollbar.set)
    # 點選清單中的車輛，自動帶入車牌（方便出場）
    self.tree.bind("<<TreeviewSelect>>", self.on_tree_select)

  # ---------- 車牌處理工具 ----------
  @staticmethod
  def normalize_plate(plate):
    """統一車牌格式：轉大寫、去除空白，並把全形「－」轉成「-」。"""
    return plate.strip().upper().replace(" ", "").replace("－", "-")

  @staticmethod
  def plate_key(plate):
    """產生比對用的鍵值（去掉「-」），讓 ABC-1234 與 ABC1234 視為同一台車。"""
    return plate.replace("-", "")

  @staticmethod
  def is_valid_plate(plate):
    """檢查車牌格式：英數字 2~4 碼 + 「-」(可省略) + 英數字 2~4 碼，且需含數字。"""
    if not re.fullmatch(r"[A-Z0-9]{2,4}-?[A-Z0-9]{2,4}", plate):
      return False
    return any(ch.isdigit() for ch in plate)

  def read_plate(self, empty_msg):
    """讀取並檢查輸入框的車牌，不合格時回傳 None。"""
    plate = self.normalize_plate(self.entry_plate.get())
    if not plate:
      messagebox.showwarning("警告", empty_msg)
      return None
    if not self.is_valid_plate(plate):
      messagebox.showerror(
          "車牌格式錯誤",
          f"「{plate}」不是有效的車牌格式！\n範例：ABC-1234、AB-1234、1234-AB",
      )
      return None
    return plate

  def generate_random_plate(self):
    letters = "ABCDEFGHJKLMNPQRSTUVWXYZ"  # 台灣車牌不使用 I、O
    while True:
      prefix = "".join(random.choice(letters) for _ in range(3))
      nums = random.randint(1000, 9999)
      plate = f"{prefix}-{nums}"
      if self.plate_key(plate) not in self.parking_lot:  # 避免產生場內已有的車牌
        break
    self.entry_plate.delete(0, tk.END)
    self.entry_plate.insert(0, plate)

  # ---------- 進場 ----------
  def car_entry(self):
    plate = self.read_plate("請先輸入或隨機產生車牌號碼！")
    if plate is None:
      return
    key = self.plate_key(plate)

    # 阻擋重複入場
    if key in self.parking_lot:
      old_plate, old_time = self.parking_lot[key]
      messagebox.showerror(
          "重複入場",
          f"車牌 {old_plate} 已經在場內，無法重複進場！\n"
          f"原進場時間：{old_time.strftime('%Y-%m-%d %H:%M:%S')}",
      )
      return

    if len(self.parking_lot) >= self.total_slots:
      messagebox.showerror("客滿", "停車場車位已滿，無法進場！")
      return

    entry_time = datetime.now()
    self.parking_lot[key] = (plate, entry_time)

    messagebox.showinfo(
        "進場成功",
        f"【柵門開啟】歡迎光臨！\n車牌：{plate}\n進場時間："
        f" {entry_time.strftime('%Y-%m-%d %H:%M:%S')}",
    )
    self.entry_plate.delete(0, tk.END)
    self.update_status()

  # ---------- 發票：載具 / 統編 ----------
  def on_invoice_type_change(self):
    """切換發票類型時，啟用/停用輸入框並顯示格式提示。"""
    kind = self.invoice_type.get()
    self.entry_invoice.delete(0, tk.END)
    if kind == "paper":
      self.entry_invoice.config(state="disabled")
      self.lbl_invoice_hint.config(text="")
    else:
      self.entry_invoice.config(state="normal")
      hint = "格式：/ + 7 碼，如 /ABC1234" if kind == "carrier" else "8 位數字"
      self.lbl_invoice_hint.config(text=hint)

  @staticmethod
  def is_valid_carrier(code):
    """手機條碼載具：第 1 碼為「/」，後面 7 碼為 0-9、A-Z、「.」「-」「+」。"""
    return re.fullmatch(r"/[0-9A-Z.+\-]{7}", code) is not None

  @staticmethod
  def is_valid_tax_id(code):
    """統一編號：8 位數字並通過檢查碼驗證（財政部規則，可被 5 整除）。"""
    if not re.fullmatch(r"\d{8}", code):
      return False
    weights = [1, 2, 1, 2, 1, 2, 4, 1]
    total = 0
    for digit, w in zip(code, weights):
      product = int(digit) * w
      total += product // 10 + product % 10
    if total % 5 == 0:
      return True
    # 第 7 碼為 7 時，乘積 28 → 2+8=10，可取 1 或 0，再試一次
    return code[6] == "7" and (total + 1) % 5 == 0

  def read_invoice(self):
    """讀取發票資訊，回傳 (說明文字) ；格式錯誤時回傳 None。"""
    kind = self.invoice_type.get()
    code = self.entry_invoice.get().strip().upper()
    if kind == "paper":
      return "紙本發票"
    if kind == "carrier":
      if not self.is_valid_carrier(code):
        messagebox.showerror(
            "載具錯誤", "手機條碼載具格式錯誤！\n格式：「/」加 7 碼英數字，例如 /ABC1234"
        )
        return None
      return f"手機載具 {code}"
    if not self.is_valid_tax_id(code):
      messagebox.showerror("統編錯誤", "統一編號錯誤！請輸入正確的 8 位數統一編號")
      return None
    return f"統一編號 {code}"

  # ---------- 出場 ----------
  def calculate_fee(self, entry_time, exit_time):
    """計費規則：
    1. 停車 1 分鐘內離場免費
    2. 超過 1 分鐘：未滿 1 小時以 1 小時計，超過的部分不足 1 小時也以 1 小時計
    """
    # 以整秒計算，避免微秒誤差讓剛好 2 小時被算成 3 小時
    duration_seconds = max(0, int((exit_time - entry_time).total_seconds()))
    if duration_seconds <= self.free_seconds:
      return duration_seconds, 0, 0
    billable_hours = max(1, math.ceil(duration_seconds / 3600))
    fee = billable_hours * self.hourly_rate
    return duration_seconds, billable_hours, fee

  @staticmethod
  def format_duration(seconds):
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h} 小時 {m} 分 {s} 秒"

  def car_exit(self):
    plate = self.read_plate("請輸入要離場的車牌號碼！")
    if plate is None:
      return
    key = self.plate_key(plate)

    # 阻擋不在場的車牌出場
    if key not in self.parking_lot:
      messagebox.showerror(
          "查無紀錄", f"車牌 {plate} 不在場內（沒有進場紀錄），無法出場！"
      )
      return

    exit_time = datetime.now()
    display_plate, entry_time = self.parking_lot[key]
    duration_seconds, billable_hours, fee = self.calculate_fee(
        entry_time, exit_time
    )

    if fee == 0:
      fee_text = f"計費：{self.free_seconds // 60} 分鐘內離場免費\n應繳費用：$0 元"
      invoice_text = "免費，不開立發票"
    else:
      # 需付費才檢查發票資訊；格式錯誤時車輛不出場，讓使用者修正
      invoice_text = self.read_invoice()
      if invoice_text is None:
        return
      fee_text = (
          f"計費時數：{billable_hours} 小時 × ${self.hourly_rate}\n"
          f"應繳費用：${fee} 元"
      )

    del self.parking_lot[key]
    messagebox.showinfo(
        "離場計費",
        f"【柵門開啟】一路順風！\n"
        f"車牌：{display_plate}\n"
        f"進場時間：{entry_time.strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"出場時間：{exit_time.strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"停放時間：{self.format_duration(duration_seconds)}\n"
        f"{fee_text}\n"
        f"發票：{invoice_text}",
    )
    self.entry_plate.delete(0, tk.END)
    self.invoice_type.set("paper")
    self.on_invoice_type_change()
    self.update_status()

  def on_tree_select(self, event):
    """點選清單中的車輛，自動把車牌帶入輸入框。"""
    selected = self.tree.selection()
    if selected:
      plate = self.tree.item(selected[0], "values")[0]
      self.entry_plate.delete(0, tk.END)
      self.entry_plate.insert(0, plate)

  # ---------- 新增功能：即時顯示每台車停放時間與目前費用 ----------
  def row_values(self, plate, entry_time, now):
    duration_seconds, _, fee = self.calculate_fee(entry_time, now)
    return (
        plate,
        entry_time.strftime("%Y-%m-%d %H:%M:%S"),
        self.format_duration(duration_seconds),
        f"${fee}",
    )

  def refresh_durations(self):
    """每秒更新清單中每台車的已停放時間與目前費用。"""
    now = datetime.now()
    for key, (plate, entry_time) in self.parking_lot.items():
      if self.tree.exists(key):
        self.tree.item(key, values=self.row_values(plate, entry_time, now))
    self.root.after(1000, self.refresh_durations)

  def update_status(self):
    # 清空現有表格
    for item in self.tree.get_children():
      self.tree.delete(item)

    # 重新填入目前在場內的車輛（iid 使用比對用車牌，方便之後更新該列）
    now = datetime.now()
    for key, (plate, entry_time) in self.parking_lot.items():
      self.tree.insert(
          "", "end", iid=key, values=self.row_values(plate, entry_time, now)
      )

    # 更新看板數字
    current_count = len(self.parking_lot)
    available = self.total_slots - current_count
    self.lbl_current.config(text=f"場內車輛: {current_count}")
    self.lbl_available.config(text=f"剩餘車位: {available}")


if __name__ == "__main__":
  root = tk.Tk()
  app = SmartParkingSystem(root)
  root.mainloop()
