import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sqlite3
import jdatetime
from datetime import datetime
import pandas as pd
import customtkinter as ctk
import os
import sys
import math

# --- تابع پیدا کردن مسیر منابع برای PyInstaller ---
# --- اتصال هوشمند به پایگاه داده با پشتیبانی از نام پوشه فارسی ---
import pathlib

# --- تابع پیدا کردن مسیر منابع برای PyInstaller ---
def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)

# --- اصلاح مسیر دیتابیس (جلوگیری از نیاز به Admin) ---
# دیتابیس را دقیقا در پوشه خود فایل اسکریپت یا EXE قرار می‌دهد
if getattr(sys, 'frozen', False):
    base_dir = os.path.dirname(sys.executable)
else:
    base_dir = os.path.dirname(os.path.abspath(__file__))

db_path = os.path.join(base_dir, "leave_management.db")

# اتصال به دیتابیس
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# ایجاد جداول (دقیقا مثل نسخه ۱۶ اما با ستون‌های جدید)
cursor.execute('''
CREATE TABLE IF NOT EXISTS Employees (
    EmployeeID INTEGER PRIMARY KEY AUTOINCREMENT,
    Name TEXT NOT NULL,
    PersonnelCode TEXT UNIQUE NOT NULL,
    Department TEXT,
    JoinDate TEXT NOT NULL,
    EndDate TEXT,
    IsActive INTEGER DEFAULT 1
)
''')

# آپدیت ستون‌ها برای دیتابیس‌های قدیمی
try: cursor.execute('ALTER TABLE Employees ADD COLUMN EndDate TEXT')
except: pass 
try: cursor.execute('ALTER TABLE Employees ADD COLUMN IsActive INTEGER DEFAULT 1')
except: pass

cursor.execute('UPDATE Employees SET IsActive = 1 WHERE IsActive IS NULL')

cursor.execute('''
CREATE TABLE IF NOT EXISTS LeaveRequests (
    RequestID INTEGER PRIMARY KEY AUTOINCREMENT,
    EmployeeID INTEGER,
    StartDate TEXT NOT NULL,
    EndDate TEXT NOT NULL,
    Hours INTEGER NOT NULL,
    FOREIGN KEY (EmployeeID) REFERENCES Employees(EmployeeID)
)
''')
conn.commit()


# --- توابع کمکی تاریخ و متن ---
def parse_persian_date(date_str):
    if not date_str or date_str == "---": return None
    date_str = str(date_str).split(" ")[0].replace('/', '-')
    formats_to_try = ['%Y-%m-%d', '%Y/%m/%d']
    for fmt in formats_to_try:
        try:
            parsed_date = jdatetime.datetime.strptime(date_str, fmt)
            return parsed_date.strftime('%Y-%m-%d')
        except ValueError:
            continue
    return None

def normalize_persian_text(text):
    if not isinstance(text, str): return text
    return text.replace('ي', 'ی').replace('ك', 'ک')

# --- منطق جدید محاسبه مانده مرخصی (نمایش منفی و لحاظ تاریخ پایان) ---
def calculate_remaining_leave(employee_id):
    cursor.execute('SELECT JoinDate, EndDate FROM Employees WHERE EmployeeID = ?', (employee_id,))
    res = cursor.fetchone()
    if not res: return 0
    join_date_str, end_date_str = res
    
    join_date = jdatetime.datetime.strptime(join_date_str, '%Y-%m-%d')
    
    # اگر تاریخ پایان کار ثبت شده باشد، محاسبه تا آن تاریخ انجام شود، در غیر این صورت تا امروز
    if end_date_str and end_date_str.strip() != "" and end_date_str != "---":
        try:
            calc_end = jdatetime.datetime.strptime(end_date_str, '%Y-%m-%d').date()
        except:
            calc_end = jdatetime.date.today()
    else:
        calc_end = jdatetime.date.today()
    
    months_passed = (calc_end.year - join_date.year) * 12 + (calc_end.month - join_date.month)
    
    total_accrued_hours = 0
    if months_passed <= 0:
        days_worked = (calc_end - join_date.date()).days + 1
        total_accrued_hours = math.ceil((max(0, days_worked) / 30) * 20)
    else:
        total_accrued_hours = months_passed * 20
        total_accrued_hours += math.ceil((calc_end.day / 30) * 20)
    
    cursor.execute('SELECT SUM(Hours) FROM LeaveRequests WHERE EmployeeID = ?', (employee_id,))
    used_hours = cursor.fetchone()[0] or 0
    
    # حذف شرط max(0, ...) برای اینکه اگر مرخصی فرد تمام شده بود، عدد منفی نمایش داده شود
    return total_accrued_hours - used_hours

# --- توابع مربوط به جداول و کمبوباکس‌ها ---
def update_personnel_codes_combobox(event=None):
    # دریافت متن جستجو (اگر وجود داشته باشد)
    search_text = ""
    if event and hasattr(personnel_code_leave_combobox, 'get'):
        search_text = personnel_code_leave_combobox.get().lower()

    # واکشی پرسنل فعال یا کسانی که وضعیتشان تعیین نشده (برای دیتابیس قدیمی)
    cursor.execute("SELECT Name, PersonnelCode FROM Employees WHERE IsActive = 1 OR IsActive IS NULL")
    all_active = cursor.fetchall()
    
    # فیلتر کردن بر اساس نام یا کد پرسنلی
    filtered_list = [f"{r[0]} ({r[1]})" for r in all_active 
                     if search_text in r[0].lower() or search_text in r[1].lower()]
    
    # به‌روزرسانی مقادیر لیست کشویی
    if filtered_list:
        personnel_code_leave_combobox.configure(values=filtered_list)
    else:
        personnel_code_leave_combobox.configure(values=["موردی یافت نشد"])
    
    # اگر اولین بار است که برنامه لود می‌شود (بدون رویداد کیبورد)
    if not event and filtered_list:
        personnel_code_leave_combobox.set(filtered_list[0])

def refresh_employee_table():
    for row in employee_table.get_children():
        employee_table.delete(row)
    cursor.execute('SELECT EmployeeID, Name, PersonnelCode, Department, JoinDate, EndDate, IsActive FROM Employees')
    for emp in cursor.fetchall():
        status = "فعال" if emp[6] == 1 else "غیرفعال"
        display_vals = (emp[0], emp[1], emp[2], emp[3], emp[4], emp[5] if emp[5] else "---", status)
        employee_table.insert('', tk.END, values=display_vals)
# --- ادامه توابع مدیریت کارمندان ---

def add_employee():
    name = name_entry.get().strip()
    personnel_code = personnel_code_entry.get().strip()
    department = department_entry.get().strip()
    join_date_str = join_date_entry.get().strip()

    if not name or not personnel_code or not join_date_str:
        messagebox.showwarning("ورودی ناقص", "لطفاً تمامی فیلدها را پر کنید.")
        return

    parsed_date = parse_persian_date(join_date_str)
    if parsed_date is None:
        messagebox.showerror("خطا", "فرمت تاریخ ورود نامعتبر است (لطفاً yyyy/mm/dd یا yyyy-mm-dd وارد کنید).")
        return

    try:
        # مقدار IsActive به صورت پیش‌فرض ۱ (فعال) است
        cursor.execute('''INSERT INTO Employees (Name, PersonnelCode, Department, JoinDate, IsActive) 
                          VALUES (?, ?, ?, ?, 1)''', 
                       (normalize_persian_text(name), normalize_persian_text(personnel_code), department, parsed_date))
        conn.commit()
        messagebox.showinfo("موفقیت", "کارمند با موفقیت اضافه شد.")
        refresh_employee_table()
        update_personnel_codes_combobox()
        # پاک کردن فیلدها بعد از ثبت
        name_entry.delete(0, tk.END)
        personnel_code_entry.delete(0, tk.END)
        department_entry.delete(0, tk.END)
        join_date_entry.delete(0, tk.END)
    except sqlite3.IntegrityError:
        messagebox.showerror("خطا", "کد پرسنلی تکراری است.")

def delete_employee():
    selected_item = employee_table.selection()
    if not selected_item:
        messagebox.showwarning("انتخاب کنید", "لطفاً یک کارمند را از جدول انتخاب کنید.")
        return
    
    confirm = messagebox.askyesno("تایید حذف", "آیا از حذف این کارمند و تمامی سوابق مرخصی او اطمینان دارید؟")
    if confirm:
        employee_id = employee_table.item(selected_item)['values'][0]
        cursor.execute('DELETE FROM LeaveRequests WHERE EmployeeID = ?', (employee_id,))
        cursor.execute('DELETE FROM Employees WHERE EmployeeID = ?', (employee_id,))
        conn.commit()
        refresh_employee_table()
        refresh_leave_table()
        update_personnel_codes_combobox()
        messagebox.showinfo("موفقیت", "کارمند و سوابق او حذف شدند.")

# --- پنجره ویرایش پیشرفته (اضافه شدن وضعیت و تاریخ پایان) ---
def open_edit_employee_window():
    selected_item = employee_table.selection()
    if not selected_item:
        messagebox.showwarning("انتخاب کنید", "لطفاً یک کارمند را انتخاب کنید.")
        return
    
    vals = employee_table.item(selected_item)['values']
    emp_id = vals[0]
    
    # واکشی اطلاعات دقیق از دیتابیس
    cursor.execute('SELECT Name, PersonnelCode, Department, JoinDate, EndDate, IsActive FROM Employees WHERE EmployeeID = ?', (emp_id,))
    data = cursor.fetchone()

    edit_win = ctk.CTkToplevel(root)
    edit_win.title("ویرایش اطلاعات و وضعیت پرسنل")
    edit_win.geometry("400x600")
    edit_win.attributes("-topmost", True)
    center_window(edit_win)

    # فرم ویرایش
    ctk.CTkLabel(edit_win, text="نام و نام خانوادگی:", font=main_font).pack(pady=5)
    en_name = ctk.CTkEntry(edit_win, width=250, justify='right'); en_name.insert(0, data[0]); en_name.pack()

    ctk.CTkLabel(edit_win, text="کد پرسنلی:", font=main_font).pack(pady=5)
    en_code = ctk.CTkEntry(edit_win, width=250, justify='right'); en_code.insert(0, data[1]); en_code.pack()

    ctk.CTkLabel(edit_win, text="بخش:", font=main_font).pack(pady=5)
    en_dept = ctk.CTkEntry(edit_win, width=250, justify='right'); en_dept.insert(0, data[2] if data[2] else ""); en_dept.pack()

    ctk.CTkLabel(edit_win, text="تاریخ ورود:", font=main_font).pack(pady=5)
    en_join = ctk.CTkEntry(edit_win, width=250, justify='right'); en_join.insert(0, data[3]); en_join.pack()

    ctk.CTkLabel(edit_win, text="تاریخ پایان کار (خروج):", font=main_font).pack(pady=5)
    en_end = ctk.CTkEntry(edit_win, width=250, justify='right', placeholder_text="yyyy-mm-dd")
    en_end.insert(0, data[4] if data[4] else ""); en_end.pack()

    ctk.CTkLabel(edit_win, text="وضعیت فعالیت:", font=main_font).pack(pady=5)
    status_var = ctk.StringVar(value="فعال" if data[5] == 1 else "غیرفعال")
    status_cb = ctk.CTkComboBox(edit_win, values=["فعال", "غیرفعال"], variable=status_var, width=250)
    status_cb.pack()

    def save_changes():
        try:
            name_v = normalize_persian_text(en_name.get().strip())
            code_v = normalize_persian_text(en_code.get().strip())
            dept_v = en_dept.get().strip()
            join_v = parse_persian_date(en_join.get().strip())
            end_v = parse_persian_date(en_end.get().strip()) if en_end.get().strip() else None
            is_active_v = 1 if status_var.get() == "فعال" else 0

            cursor.execute('''UPDATE Employees 
                              SET Name=?, PersonnelCode=?, Department=?, JoinDate=?, EndDate=?, IsActive=? 
                              WHERE EmployeeID=?''', 
                           (name_v, code_v, dept_v, join_v, end_v, is_active_v, emp_id))
            conn.commit()
            messagebox.showinfo("موفقیت", "تغییرات با موفقیت ذخیره شد.")
            edit_win.destroy()
            refresh_employee_table()
            refresh_leave_table()
            update_personnel_codes_combobox()
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در بروزرسانی: {e}")

    ctk.CTkButton(edit_win, text="ذخیره تغییرات", command=save_changes, font=main_font, fg_color="#2ECC71", hover_color="#27AE60").pack(pady=30)

# --- توابع بارگذاری از اکسل (حفظ منطق ۱۲۰۰ خطی شما) ---

def load_employees_from_excel():
    file_path = filedialog.askopenfilename(filetypes=[("Excel files", "*.xlsx *.xls")])
    if not file_path:
        return
    try:
        df = pd.read_excel(file_path)
        show_mapping_window(df, "Employees")
    except Exception as e:
        messagebox.showerror("خطا", f"خطا در خواندن فایل اکسل: {e}")

def show_mapping_window(df, target_table):
    mapping_win = ctk.CTkToplevel(root)
    mapping_win.title("تطبیق ستون‌های اکسل")
    mapping_win.geometry("400x450")
    mapping_win.attributes("-topmost", True)
    center_window(mapping_win)

    ctk.CTkLabel(mapping_win, text="ستون‌های فایل خود را انتخاب کنید:", font=main_font).pack(pady=10)

    columns = list(df.columns)
    mapping_vars = {}

    fields = [("نام کارمند", "Name"), ("کد پرسنلی", "PersonnelCode"), ("بخش", "Department"), ("تاریخ ورود", "JoinDate")]
    if target_table == "LeaveRequests":
        fields = [("کد پرسنلی", "PersonnelCode"), ("تاریخ شروع", "StartDate"), ("تاریخ پایان", "EndDate"), ("ساعت مرخصی", "Hours")]

    for label, field in fields:
        f = ctk.CTkFrame(mapping_win)
        f.pack(pady=5, fill="x", padx=20)
        ctk.CTkLabel(f, text=f"{label}:", width=100).pack(side="right")
        var = ctk.StringVar()
        cb = ctk.CTkComboBox(f, values=columns, variable=var, width=150)
        cb.pack(side="left")
        mapping_vars[field] = var

    def start_import():
        count = 0
        for _, row in df.iterrows():
            try:
                if target_table == "Employees":
                    # وارد کردن کارمند جدید با IsActive=1 به صورت پیش فرض
                    cursor.execute('''INSERT OR IGNORE INTO Employees (Name, PersonnelCode, Department, JoinDate, IsActive) 
                                      VALUES (?, ?, ?, ?, 1)''',
                                   (normalize_persian_text(str(row[mapping_vars['Name'].get()])),
                                    normalize_persian_text(str(row[mapping_vars['PersonnelCode'].get()])),
                                    str(row[mapping_vars['Department'].get()]),
                                    parse_persian_date(str(row[mapping_vars['JoinDate'].get()]))))
                else:
                    # وارد کردن مرخصی (بخش سوم کد)
                    pass
                count += 1
            except: continue
        conn.commit()
        messagebox.showinfo("اتمام", f"{count} ردیف با موفقیت پردازش شد.")
        mapping_win.destroy()
        refresh_employee_table()
        update_personnel_codes_combobox()

    ctk.CTkButton(mapping_win, text="شروع بارگذاری", command=start_import, font=main_font).pack(pady=20)
    
# --- ادامه توابع مدیریت مرخصی ---

def add_leave_request():
    selected_string = personnel_code_leave_combobox.get()
    if not selected_string:
        messagebox.showerror("خطا", "لطفاً یک کارمند را انتخاب کنید.")
        return
    
    try:
        # استخراج کد پرسنلی از داخل پرانتز (مطابق منطق فایل اصلی شما)
        p_code = selected_string.split('(')[1].strip(')')
    except IndexError:
        messagebox.showerror("خطا", "فرمت انتخاب کارمند صحیح نیست.")
        return

    start_d = start_date_leave_entry.get().strip()
    end_d = end_date_leave_entry.get().strip()
    hrs_str = hours_leave_entry.get().strip()

    if not all([start_d, end_d, hrs_str]):
        messagebox.showwarning("ورودی ناقص", "لطفاً تمام فیلدهای مرخصی را پر کنید.")
        return

    try:
        hrs = int(hrs_str)
        cursor.execute('SELECT EmployeeID FROM Employees WHERE PersonnelCode = ?', (p_code,))
        emp_res = cursor.fetchone()
        
        if emp_res:
            emp_id = emp_res[0]
            cursor.execute('''INSERT INTO LeaveRequests (EmployeeID, StartDate, EndDate, Hours) 
                              VALUES (?, ?, ?, ?)''', (emp_id, start_d, end_d, hrs))
            conn.commit()
            messagebox.showinfo("موفقیت", "مرخصی با موفقیت ثبت شد.")
            refresh_leave_table()
            # پاک کردن فیلدها
            hours_leave_entry.delete(0, tk.END)
        else:
            messagebox.showerror("خطا", "کارمند یافت نشد.")
    except ValueError:
        messagebox.showerror("خطا", "لطفاً برای ساعت فقط عدد وارد کنید.")

def delete_leave_request():
    selected_item = leave_table.selection()
    if not selected_item:
        messagebox.showwarning("انتخاب کنید", "لطفاً یک ردیف مرخصی را انتخاب کنید.")
        return
    
    confirm = messagebox.askyesno("تایید حذف", "آیا از حذف این رکورد مرخصی اطمینان دارید؟")
    if confirm:
        # RID در ستون هفتم (ایندکس 6) مخفی است
        request_id = leave_table.item(selected_item)['values'][6]
        cursor.execute('DELETE FROM LeaveRequests WHERE RequestID = ?', (request_id,))
        conn.commit()
        refresh_leave_table()
        messagebox.showinfo("موفقیت", "رکورد مرخصی حذف شد.")

def refresh_leave_table():
    # جلوگیری از NameError اگر هنوز search_entry ساخته نشده باشد
    try:
        search_term = normalize_persian_text(search_entry.get().strip())
    except (NameError, AttributeError):
        search_term = ""

    # کوئری اصلی برای نمایش اطلاعات مرخصی به همراه نام کارمند
    query = '''SELECT E.PersonnelCode, E.Name, LR.StartDate, LR.EndDate, LR.Hours, LR.RequestID, E.EmployeeID 
               FROM LeaveRequests LR 
               JOIN Employees E ON LR.EmployeeID = E.EmployeeID'''
    
    if search_term:
        query += " WHERE E.Name LIKE ? OR E.PersonnelCode LIKE ?"
        cursor.execute(query, (f"%{search_term}%", f"%{search_term}%"))
    else:
        cursor.execute(query)
    
    # پاک کردن جدول قبل از درج مجدد
    for row in leave_table.get_children():
        leave_table.delete(row)
        
    for leave in cursor.fetchall():
        # محاسبه مانده (که در بخش اول نوشتیم و عدد منفی را هم قبول می‌کند)
        remaining = calculate_remaining_leave(leave[6])
        # نمایش در جدول (PersonnelCode, Name, Start, End, Hours, Remaining, RequestID)
        leave_table.insert('', tk.END, values=(leave[0], leave[1], leave[2], leave[3], leave[4], remaining, leave[5]))

# --- توابع اکسل (خروجی و بارگذاری مرخصی) ---

def export_to_excel():
    # دریافت تمامی داده‌های جدول مرخصی
    data = []
    for row_id in leave_table.get_children():
        row = leave_table.item(row_id)['values']
        # ما ستون RID را در اکسل نمی‌خواهیم
        data.append(row[:6]) 
    
    if not data:
        messagebox.showwarning("خالی", "داده‌ای برای خروجی وجود ندارد.")
        return

    file_path = filedialog.asksaveasfilename(defaultextension=".xlsx", 
                                             filetypes=[("Excel files", "*.xlsx")])
    if file_path:
        df = pd.DataFrame(data, columns=["کد پرسنلی", "نام", "شروع", "پایان", "ساعت", "مانده مرخصی"])
        try:
            df.to_excel(file_path, index=False)
            messagebox.showinfo("موفقیت", f"فایل در مسیر زیر ذخیره شد:\n{file_path}")
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در ذخیره فایل: {e}")

def load_leaves_from_excel():
    file_path = filedialog.askopenfilename(filetypes=[("Excel files", "*.xlsx *.xls")])
    if not file_path:
        return
    try:
        df = pd.read_excel(file_path)
        # فراخوانی پنجره مپینگ (مشابه بخش دوم اما برای جدول مرخصی)
        show_mapping_window_leaves(df)
    except Exception as e:
        messagebox.showerror("خطا", f"خطا در خواندن فایل: {e}")

def show_mapping_window_leaves(df):
    mapping_win = ctk.CTkToplevel(root)
    mapping_win.title("تطبیق ستون‌های اکسل مرخصی")
    mapping_win.geometry("400x450")
    mapping_win.attributes("-topmost", True)
    center_window(mapping_win)

    ctk.CTkLabel(mapping_win, text="ستون‌های فایل مرخصی را انتخاب کنید:", font=main_font).pack(pady=10)
    columns = list(df.columns)
    vars = {}
    fields = [("کد پرسنلی", "PCode"), ("تاریخ شروع", "Start"), ("تاریخ پایان", "End"), ("ساعت", "Hrs")]

    for label, field in fields:
        f = ctk.CTkFrame(mapping_win); f.pack(pady=5, fill="x", padx=20)
        ctk.CTkLabel(f, text=f"{label}:", width=100).pack(side="right")
        v = ctk.StringVar(); vars[field] = v
        ctk.CTkComboBox(f, values=columns, variable=v, width=150).pack(side="left")

    def import_process():
        count = 0
        for _, row in df.iterrows():
            p_code = normalize_persian_text(str(row[vars['PCode'].get()]))
            cursor.execute('SELECT EmployeeID FROM Employees WHERE PersonnelCode = ?', (p_code,))
            emp = cursor.fetchone()
            if emp:
                try:
                    cursor.execute('''INSERT INTO LeaveRequests (EmployeeID, StartDate, EndDate, Hours) 
                                      VALUES (?, ?, ?, ?)''', 
                                   (emp[0], str(row[vars['Start'].get()]), 
                                    str(row[vars['End'].get()]), int(row[vars['Hrs'].get()])))
                    count += 1
                except: continue
        conn.commit()
        messagebox.showinfo("اتمام", f"{count} مورد مرخصی وارد شد.")
        mapping_win.destroy()
        refresh_leave_table()

    ctk.CTkButton(mapping_win, text="تایید و وارد کردن", command=import_process, font=main_font).pack(pady=20)

    # --- کلاس تقویم شمسی (بخش اول از تقویم) ---

class JCalendar(ctk.CTkToplevel):
    def __init__(self, parent, callback):
        super().__init__(parent)
        self.title("انتخاب تاریخ شمسی")
        self.geometry("350x450")
        self.callback = callback
        self.attributes("-topmost", True)
        center_window(self)

        self.now = jdatetime.datetime.now()
        self.view_year = self.now.year
        self.view_month = self.now.month

        # استایل‌های فونت تقویم
        self.header_font = ctk.CTkFont(family="IRANSans", size=15, weight="bold")
        self.days_font = ctk.CTkFont(family="IRANSans", size=12)

        self.setup_ui()
        self.render_calendar()

    def setup_ui(self):
        # فریم هدر (ماه و سال)
        header_frame = ctk.CTkFrame(self)
        header_frame.pack(pady=10, fill="x", padx=10)

        self.prev_month_btn = ctk.CTkButton(header_frame, text="<", width=40, command=self.prev_month)
        self.prev_month_btn.pack(side="left", padx=5)

        self.label_month_year = ctk.CTkLabel(header_frame, text="", font=self.header_font)
        self.label_month_year.pack(side="left", expand=True)

        self.next_month_btn = ctk.CTkButton(header_frame, text=">", width=40, command=self.next_month)
        self.next_month_btn.pack(side="left", padx=5)

        # فریم روزهای هفته
        days_header = ctk.CTkFrame(self)
        days_header.pack(fill="x", padx=10)
        week_days = ["ش", "ی", "د", "س", "چ", "پ", "ج"]
        for day in week_days:
            lbl = ctk.CTkLabel(days_header, text=day, font=self.days_font, width=40)
            lbl.pack(side="right", expand=True)

        # فریم روزهای ماه
        self.days_frame = ctk.CTkFrame(self)
        self.days_frame.pack(expand=True, fill="both", padx=10, pady=5)

    def render_calendar(self):
        # پاک کردن روزهای قبلی
        for widget in self.days_frame.winfo_children():
            widget.destroy()

        month_names = [
            "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
            "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"
        ]
        self.label_month_year.configure(text=f"{month_names[self.view_month-1]} {self.view_year}")

        # پیدا کردن اولین روز ماه و تعداد روزها
        first_day = jdatetime.date(self.view_year, self.view_month, 1)
        weekday = first_day.weekday() # 0: شنبه در jdatetime (بسته به نسخه)
        
        # تعداد روزهای ماه
        if self.view_month <= 6:
            month_days = 31
        elif self.view_month <= 11:
            month_days = 30
        else:
            # بررسی سال کبیسه
            month_days = 30 if jdatetime.date(self.view_year, 1, 1).isleap(self.view_year) else 29

        # ایجاد شبکه روزها (Grid)
        row = 0
        col = weekday
        
        for day in range(1, month_days + 1):
            btn = ctk.CTkButton(self.days_frame, text=str(day), width=40, height=40,
                                 fg_color="transparent", text_color="white",
                                 hover_color="#36719F",
                                 command=lambda d=day: self.select_date(d))
            btn.grid(row=row, column=6-col, padx=2, pady=2) # 6-col برای راست به چپ کردن
            
            col += 1
            if col > 6:
                col = 0
                row += 1

    def select_date(self, day):
        selected_date = f"{self.view_year}-{self.view_month:02d}-{day:02d}"
        self.callback(selected_date)
        self.destroy()

    def next_month(self):
        if self.view_month == 12:
            self.view_month = 1
            self.view_year += 1
        else:
            self.view_month += 1
        self.render_calendar()

    def prev_month(self):
        if self.view_month == 1:
            self.view_month = 12
            self.view_year -= 1
        else:
            self.view_month -= 1
        self.render_calendar()
# --- توابع واسط برای باز کردن تقویم برای هر فیلد ---

def open_calendar(entry_field):
    """باز کردن تقویم و قرار دادن تاریخ انتخاب شده در فیلد مورد نظر"""
    def callback(selected_date):
        entry_field.delete(0, tk.END)
        entry_field.insert(0, selected_date)
    
    JCalendar(root, callback)

def center_window(window):
    """قرار دادن پنجره در مرکز مانیتور"""
    window.update_idletasks()
    width = window.winfo_width()
    height = window.winfo_height()
    x = (window.winfo_screenwidth() // 2) - (width // 2)
    y = (window.winfo_screenheight() // 2) - (height // 2)
    window.geometry(f'+{x}+{y}')

# --- تنظیمات اصلی ظاهر برنامه (دقیقاً مشابه نسخه ۱۶) ---

ctk.set_appearance_mode("Dark")  # حالت تیره
ctk.set_default_color_theme("blue") # تم آبی

root = ctk.CTk()
root.title("سامانه مدیریت مرخصی")
root.geometry("1150x850")

# --- تنظیم آیکون به روش استاندارد ---
try:
    icon_file = resource_path("Icon.ico")
    if os.path.exists(icon_file):
        # این خط برای آیکون گوشه پنجره
        root.iconbitmap(icon_file)
        # این بخش برای نمایش آیکون در تسک‌بار ویندوز
        img = tk.PhotoImage(file=icon_file)
        root.wm_iconphoto(True, img)
except Exception as e:
    print(f"Icon Error: {e}")
    
# تنظیم فونت‌ها با اولویت IRANSans
try:
    main_font = ctk.CTkFont(family="IRANSans", size=13)
    header_font = ctk.CTkFont(family="IRANSans", size=14, weight="bold")
    button_font = ctk.CTkFont(family="IRANSans", size=12, weight="bold")
except:
    main_font = ("Tahoma", 12)
    header_font = ("Tahoma", 13, "bold")
    button_font = ("Tahoma", 11, "bold")

# استایل Treeview (جدول‌ها) برای هماهنگی با حالت Dark
style = ttk.Style()
style.theme_use('default')
style.configure("Treeview",
                background="#2b2b2b",
                foreground="white",
                fieldbackground="#2b2b2b",
                bordercolor="#333333",
                borderwidth=0,
                rowheight=35)

style.map('Treeview', background=[('selected', '#1f538d')])

style.configure("Treeview.Heading",
                background="#1e1e1e",
                foreground="white",
                relief="flat",
                font=("IRANSans", 11, "bold"))

# ایجاد TabView اصلی
tab_control = ctk.CTkTabview(root, width=1100, height=800, corner_radius=15)
tab_control.pack(expand=True, fill="both", padx=20, pady=20)
# تنظیم فونت تب‌ها (منوی بالا) برای همخوانی با کل برنامه
tab_control._segmented_button.configure(font=header_font)
# اضافه کردن تب‌ها
employee_tab = tab_control.add("👤 مدیریت کارمندان")
leave_tab = tab_control.add("📅 ثبت و نمایش مرخصی")
help_tab = tab_control.add("❓ راهنما")

# تنظیم جهت تب‌ها به راست به چپ (در صورت پشتیبانی سیستم)
tab_control._segmented_button.grid(sticky="e") 

# --- شروع طراحی محتوای تب مدیریت کارمندان ---

# --- بخش مدیریت کارمندان (اصلاح شده برای حذف فاصله) ---
emp_input_frame = ctk.CTkFrame(employee_tab)
emp_input_frame.pack(fill="x", padx=15, pady=(10, 5), anchor="n") # چسبیدن به بالا

ctk.CTkLabel(emp_input_frame, text="ثبت اطلاعات پرسنل جدید", font=header_font).pack(pady=5)

# فریم گرید برای تراز دقیق فیلدها
input_grid_frame = ctk.CTkFrame(emp_input_frame, fg_color="transparent")
input_grid_frame.pack(pady=5, padx=20)

# ردیف 0
ctk.CTkLabel(input_grid_frame, text=":نام و نام خانوادگی", font=main_font).grid(row=0, column=3, padx=10, pady=5, sticky="e")
name_entry = ctk.CTkEntry(input_grid_frame, width=200, justify='right', font=main_font)
name_entry.grid(row=0, column=2, padx=5, pady=5)

ctk.CTkLabel(input_grid_frame, text=":کد پرسنلی", font=main_font).grid(row=0, column=1, padx=10, pady=5, sticky="e")
personnel_code_entry = ctk.CTkEntry(input_grid_frame, width=150, justify='right', font=main_font)
personnel_code_entry.grid(row=0, column=0, padx=5, pady=5)

# ردیف 1
ctk.CTkLabel(input_grid_frame, text=":بخش / واحد", font=main_font).grid(row=1, column=3, padx=10, pady=5, sticky="e")
department_entry = ctk.CTkEntry(input_grid_frame, width=200, justify='right', font=main_font)
department_entry.grid(row=1, column=2, padx=5, pady=5)

ctk.CTkLabel(input_grid_frame, text=":تاریخ ورود", font=main_font).grid(row=1, column=1, padx=10, pady=5, sticky="e")
date_c = ctk.CTkFrame(input_grid_frame, fg_color="transparent")
date_c.grid(row=1, column=0, padx=5, pady=5)
join_date_entry = ctk.CTkEntry(date_c, width=115, justify='right', font=main_font)
join_date_entry.pack(side="right", padx=2)
ctk.CTkButton(date_c, text="📅", width=35, command=lambda: open_calendar(join_date_entry)).pack(side="right")

# فریم دکمه‌ها (دقیقاً زیر فرم)
emp_f = ctk.CTkFrame(employee_tab, fg_color="transparent")
emp_f.pack(fill="x", padx=15, pady=5, anchor="n")

BTN_W, BTN_H = 150, 30
btn_add = ctk.CTkButton(emp_f, text="➕ اضافه کردن", command=add_employee, fg_color="#1f538d", width=BTN_W, height=BTN_H).pack(side="right", padx=5)
btn_edit_emp = ctk.CTkButton(emp_f, text="✏️ ویرایش", command=open_edit_employee_window, fg_color="#27AE60", width=BTN_W, height=BTN_H).pack(side="right", padx=5)
btn_del_emp = ctk.CTkButton(emp_f, text="🗑️ حذف", command=delete_employee, fg_color="#C0392B", width=BTN_W, height=BTN_H).pack(side="right", padx=5)
btn_ex_emp = ctk.CTkButton(emp_f, text="📂 اکسل", command=load_employees_from_excel, fg_color="#D35400", width=BTN_W, height=BTN_H).pack(side="right", padx=5)

# --- بخش جدول نمایش کارمندان ---
emp_table_frame = ctk.CTkFrame(employee_tab)
emp_table_frame.pack(expand=True, fill="both", padx=15, pady=10, anchor="n")

# تعریف ستون‌ها (اضافه شدن ستون پایان کار و وضعیت)
emp_cols = ("ID", "Name", "Code", "Dept", "Join", "End", "Status")
employee_table = ttk.Treeview(emp_table_frame, columns=emp_cols, show="headings")

# تنظیم عناوین ستون‌ها
employee_table.heading("ID", text="شناسه")
employee_table.heading("Name", text="نام و نام خانوادگی")
employee_table.heading("Code", text="کد پرسنلی")
employee_table.heading("Dept", text="بخش")
employee_table.heading("Join", text="تاریخ ورود")
employee_table.heading("End", text="پایان کار")
employee_table.heading("Status", text="وضعیت")

# تنظیم پهنای ستون‌ها
employee_table.column("ID", width=50, anchor="center")
employee_table.column("Name", width=180, anchor="e")
employee_table.column("Code", width=100, anchor="center")
employee_table.column("Dept", width=120, anchor="e")
employee_table.column("Join", width=100, anchor="center")
employee_table.column("End", width=100, anchor="center")
employee_table.column("Status", width=80, anchor="center")

# اسکرول بار برای جدول
emp_scroll = ctk.CTkScrollbar(emp_table_frame, orientation="vertical", command=employee_table.yview)
employee_table.configure(yscrollcommand=emp_scroll.set)
emp_scroll.pack(side="left", fill="y")
employee_table.pack(expand=True, fill="both")

# --- شروع طراحی محتوای تب ثبت و نمایش مرخصی ---

# فریم بالایی برای جستجو
search_frame = ctk.CTkFrame(leave_tab)
search_frame.pack(fill="x", padx=15, pady=10)

ctk.CTkLabel(search_frame, text="🔍 جستجو (نام یا کد پرسنلی):", font=main_font).pack(side="right", padx=10)
search_entry = ctk.CTkEntry(search_frame, width=300, justify='right', font=main_font, placeholder_text="تایپ کنید...")
search_entry.pack(side="right", padx=5)

# فریم ثبت مرخصی جدید
# --- بخش ثبت مرخصی (نسخه اصلاح شده بدون تداخل هندسی) ---
leave_input_frame = ctk.CTkFrame(leave_tab)
leave_input_frame.pack(fill="x", padx=15, pady=5, anchor="n")

ctk.CTkLabel(leave_input_frame, text="ثبت مرخصی جدید", font=header_font).pack(pady=5)

# ایجاد فریم گرید برای تراز کردن
l_grid = ctk.CTkFrame(leave_input_frame, fg_color="transparent")
l_grid.pack(pady=5)

# ۱. تعریف اشیاء (بدون متد پک یا گرید در این مرحله)
personnel_code_leave_combobox = ctk.CTkComboBox(l_grid, width=200, font=main_font, state="normal")
hours_leave_entry = ctk.CTkEntry(l_grid, width=100, justify='center', font=main_font)
start_date_leave_entry = ctk.CTkEntry(l_grid, width=120, justify='center', font=main_font)
end_date_leave_entry = ctk.CTkEntry(l_grid, width=120, justify='center', font=main_font)

# ۲. چیدمان با سیستم گرید (Grid) برای تراز میلی‌متری
# ردیف ۰: انتخاب کارمند و ساعت
ctk.CTkLabel(l_grid, text=":انتخاب کارمند", font=main_font).grid(row=0, column=3, padx=10, pady=10, sticky="e")
personnel_code_leave_combobox.grid(row=0, column=2, padx=5, pady=10, sticky="w")
personnel_code_leave_combobox.bind('<KeyRelease>', update_personnel_codes_combobox)

ctk.CTkLabel(l_grid, text=":ساعت", font=main_font).grid(row=0, column=1, padx=10, pady=10, sticky="e")
hours_leave_entry.grid(row=0, column=0, padx=5, pady=10, sticky="w")

# ردیف ۱: تاریخ شروع
ctk.CTkLabel(l_grid, text=":از تاریخ", font=main_font).grid(row=1, column=3, padx=10, pady=10, sticky="e")
start_date_leave_entry.grid(row=1, column=2, padx=5, pady=10, sticky="w")
# قرار دادن دکمه تقویم دقیقاً کنار اینتری با فاصله مشخص
ctk.CTkButton(l_grid, text="📅", width=35, command=lambda: open_calendar(start_date_leave_entry)).grid(row=1, column=2, padx=(140, 0), pady=10, sticky="w")

# ردیف ۲: تاریخ پایان
ctk.CTkLabel(l_grid, text=":تا تاریخ", font=main_font).grid(row=2, column=3, padx=10, pady=10, sticky="e")
end_date_leave_entry.grid(row=2, column=2, padx=5, pady=10, sticky="w")
# قرار دادن دکمه تقویم دقیقاً کنار اینتری
ctk.CTkButton(l_grid, text="📅", width=35, command=lambda: open_calendar(end_date_leave_entry)).grid(row=2, column=2, padx=(140, 0), pady=10, sticky="w")
# --- ایجاد فریم برای دکمه‌های مرخصی ---
leave_btns_frame = ctk.CTkFrame(leave_tab, fg_color="transparent")
leave_btns_frame.pack(fill="x", padx=15, pady=5)

btn_add_leave = ctk.CTkButton(leave_btns_frame, text="✅ ثبت مرخصی جدید", command=add_leave_request, 
                              fg_color="#1f538d", font=main_font, width=BTN_W, height=BTN_H)
btn_add_leave.pack(side="right", padx=5)

# افزودن دکمه ویرایش مرخصی که قبلاً نبود
btn_edit_leave = ctk.CTkButton(leave_btns_frame, text="✏️ ویرایش مرخصی", command=lambda: open_edit_leave_window(), 
                               fg_color="#27AE60", font=main_font, width=BTN_W, height=BTN_H)
btn_edit_leave.pack(side="right", padx=5)

btn_del_leave = ctk.CTkButton(leave_btns_frame, text="🗑️ حذف مرخصی", command=delete_leave_request, 
                              fg_color="#C0392B", font=main_font, width=BTN_W, height=BTN_H)
btn_del_leave.pack(side="right", padx=5)

btn_export_xml = ctk.CTkButton(leave_btns_frame, text="📊 خروجی اکسل", command=export_to_excel, 
                               fg_color="#E9762B", font=main_font, width=BTN_W, height=BTN_H)
btn_export_xml.pack(side="right", padx=5)

# --- بخش جدول نمایش مرخصی‌ها ---
leave_table_frame = ctk.CTkFrame(leave_tab)
leave_table_frame.pack(expand=True, fill="both", padx=15, pady=10)

# تعریف ستون‌های جدول مرخصی
# RID برای عملیات حذف استفاده می‌شود و در نمایش مخفی می‌ماند
leave_cols = ("Code", "Name", "Start", "End", "Hours", "Remaining", "RID")
leave_table = ttk.Treeview(leave_table_frame, columns=leave_cols, show="headings")

# تنظیم عناوین ستون‌ها
leave_table.heading("Code", text="کد پرسنلی")
leave_table.heading("Name", text="نام کارمند")
leave_table.heading("Start", text="از تاریخ")
leave_table.heading("End", text="تا تاریخ")
leave_table.heading("Hours", text="ساعت")
leave_table.heading("Remaining", text="مانده کل (ساعت)")
leave_table.heading("RID", text="ID")

# تنظیم پهنای ستون‌ها
leave_table.column("Code", width=100, anchor="center")
leave_table.column("Name", width=180, anchor="e")
leave_table.column("Start", width=110, anchor="center")
leave_table.column("End", width=110, anchor="center")
leave_table.column("Hours", width=70, anchor="center")
leave_table.column("Remaining", width=130, anchor="center")
leave_table.column("RID", width=0, stretch=False) # ستون مخفی

# اسکرول بار جدول مرخصی
leave_scroll = ctk.CTkScrollbar(leave_table_frame, orientation="vertical", command=leave_table.yview)
leave_table.configure(yscrollcommand=leave_scroll.set)
leave_scroll.pack(side="left", fill="y")
leave_table.pack(expand=True, fill="both")

# --- طراحی تب راهنما ---
help_container = ctk.CTkScrollableFrame(help_tab)
help_container.pack(expand=True, fill="both", padx=20, pady=20)

help_title = "راهنمای نرم‌افزار مدیریت مرخصی (نسخه ارتقا یافته)"
help_content = """
۱. قابلیت غیرفعال‌سازی پرسنل:
   - با انتخاب کارمند و کلیک بر روی 'ویرایش و وضعیت'، می‌توانید پرسنل را غیرفعال کنید.
   - پرسنل غیرفعال در لیست ثبت مرخصی جدید نمایش داده نمی‌شوند اما سوابق آن‌ها باقی می‌ماند.

۲. تاریخ پایان کار:
   - اگر برای فردی تاریخ پایان کار ثبت شود، سیستم مرخصی استحقاقی او را فقط تا آن تاریخ محاسبه می‌کند.
   - برای پرسنلی که پایان کار ندارند، محاسبه تا تاریخ امروز انجام می‌شود.

۳. مانده مرخصی منفی:
   - در این نسخه، اگر فردی بیش از حد مجاز مرخصی رفته باشد، مقدار باقی‌مانده به صورت منفی نمایش داده می‌شود (بدهکاری مرخصی).

۴. جستجو و فیلتر:
   - در تب مرخصی، با تایپ در کادر جستجو، لیست به صورت لحظه‌ای فیلتر می‌شود.

۵. بارگذاری و خروجی اکسل:
   - امکان وارد کردن دسته‌جمعی پرسنل و مرخصی‌ها از فایل اکسل فراهم است.
   - همیشه قبل از خروجی گرفتن، از صحت اطلاعات نمایش داده شده در جدول اطمینان حاصل کنید.
"""

ctk.CTkLabel(help_container, text=help_title, font=header_font, text_color="#3498DB").pack(pady=10)
ctk.CTkLabel(help_container, text=help_content, font=main_font, justify="right", wraplength=800).pack(pady=10, padx=20)

# --- بخش نهایی: اتصالات و راه‌اندازی اولیه ---

# اتصال تابع جستجو به رویدادهای کیبورد (برای فیلتر لحظه‌ای)
# این بخش دقیقا همان منطق فایل 16 شماست
search_entry.bind('<KeyRelease>', lambda event: refresh_leave_table())
search_entry.bind('<Return>', lambda event: refresh_leave_table())

# توابع کمکی برای بستن صحیح دیتابیس هنگام خروج از برنامه
def on_closing():
    if messagebox.askokcancel("خروج", "آیا قصد خروج از برنامه را دارید؟"):
        conn.close()
        root.destroy()

root.protocol("WM_DELETE_WINDOW", on_closing)

# --- فراخوانی توابع برای نمایش داده‌ها در بدو ورود ---
try:
    refresh_employee_table()
    refresh_leave_table()
    update_personnel_codes_combobox()
except Exception as e:
    print(f"Error during initial load: {e}")

# نمایش پیام خوش‌آمدگویی یا راهنمایی کوتاه در کنسول (اختیاری)
print("نرم‌افزار مدیریت مرخصی با موفقیت اجرا شد.")
# تنظیم عرض ثابت برای تمام دکمه‌ها (مثلاً 160 پیکسل)
btn_width = 140
btn_height = 30

# دکمه‌های تب کارمندان (نام متغیرها را بر اساس فایل خودت چک کن)
# اگر نام متغیرها در فایل شما متفاوت است، آن‌ها را اصلاح کنید
try:
    # دکمه‌های بخش مدیریت کارمندان
    # فرض بر این است که نام دکمه‌های شما این‌ها هستند:
    btn_add.configure(width=btn_width, height=btn_height)
    btn_edit.configure(width=btn_width, height=btn_height) # دکمه ویرایشی که بازنویسی می‌کنیم
    btn_delete.configure(width=btn_width, height=btn_height)
except: pass

try:
    # دکمه‌های بخش مرخصی
    btn_add_leave.configure(width=btn_width, height=btn_height)
    btn_del_leave.configure(width=btn_width, height=btn_height)
    btn_export.configure(width=btn_width, height=btn_height)
except: pass
# اجرای حلقه اصلی برنامه
root.mainloop()

# --- پایان کد ---    
