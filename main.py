import sqlite3
import math
from kivymd.app import MDApp
from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDRaisedButton, MDFlatButton, MDIconButton
from kivymd.uix.textfield import MDTextField
from kivymd.uix.label import MDLabel
from kivymd.uix.card import MDCard
from kivymd.uix.dialog import MDDialog
from kivymd.uix.list import MDList, TwoLineAvatarIconListItem, IconLeftWidget
from kivymd.uix.menu import MDDropdownMenu
from kivymd.uix.bottomnavigation import MDBottomNavigation, MDBottomNavigationItem
from kivy.uix.scrollview import ScrollView
from kivy.uix.boxlayout import BoxLayout
from kivy.metrics import dp

# -------------------------------------------------------------------
# DATABASE INITIALIZATION
# -------------------------------------------------------------------
def get_db_connection():
    conn = sqlite3.connect("inventory.db")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 0,
            unit_price REAL NOT NULL DEFAULT 0.0,
            is_active INTEGER NOT NULL DEFAULT 1
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            quantity_sold INTEGER,
            discount_per_pack REAL DEFAULT 0.0,
            total_discount REAL DEFAULT 0.0,
            excess_per_pack REAL DEFAULT 0.0,
            total_excess REAL DEFAULT 0.0,
            total_price REAL,
            payment_status TEXT DEFAULT 'Cash',
            customer_name TEXT DEFAULT '',
            sale_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (product_id) REFERENCES products (id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS credit_payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_name TEXT NOT NULL,
            amount_paid REAL NOT NULL,
            payment_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

# -------------------------------------------------------------------
# KIVYMD ANDROID APP
# -------------------------------------------------------------------
class FertilizerAndroidApp(MDApp):
    dialog = None
    cart_items = []

    def build(self):
        self.theme_cls.theme_style = "Dark"
        self.theme_cls.primary_palette = "LightBlue"
        self.theme_cls.accent_palette = "Teal"

        init_db()

        screen = MDScreen()
        nav = MDBottomNavigation()

        # 1. Stock Inventory Tab
        self.tab_stock = MDBottomNavigationItem(
            name='tab_stock', text='Inventory', icon='package-variant-closed'
        )
        self.setup_stock_tab()

        # 2. POS / Multi-Item Sales Tab
        self.tab_pos = MDBottomNavigationItem(
            name='tab_pos', text='POS Billing', icon='cart'
        )
        self.setup_pos_tab()

        # 3. Credit Ledger Tab
        self.tab_credit = MDBottomNavigationItem(
            name='tab_credit', text='Dues Ledger', icon='account-cash'
        )
        self.setup_credit_tab()

        nav.add_widget(self.tab_stock)
        nav.add_widget(self.tab_pos)
        nav.add_widget(self.tab_credit)

        screen.add_widget(nav)
        return screen

    def on_start(self):
        self.refresh_stock_list()
        self.refresh_credit_ledger()

    # ---------------------------------------------------------------
    # 1. STOCK INVENTORY TAB LOGIC
    # ---------------------------------------------------------------
    def setup_stock_tab(self):
        layout = BoxLayout(orientation='vertical', padding=dp(12), spacing=dp(10))

        # Add Item Form Card
        form_card = MDCard(orientation='vertical', padding=dp(12), spacing=dp(8), size_hint_y=None, height=dp(220))
        form_card.add_widget(MDLabel(text="Add / Restock Product", font_style="H6", bold=True))

        self.input_prod_name = MDTextField(hint_text="Product Name (e.g. Urea 50kg)")
        self.input_prod_qty = MDTextField(hint_text="Stock Quantity", input_filter="int")
        self.input_prod_price = MDTextField(hint_text="Unit Price (₹)", input_filter="float")

        save_btn = MDRaisedButton(text="Save Product", on_release=self.save_product)

        form_card.add_widget(self.input_prod_name)
        form_card.add_widget(self.input_prod_qty)
        form_card.add_widget(self.input_prod_price)
        form_card.add_widget(save_btn)

        layout.add_widget(form_card)

        # Inventory Scrollable List
        scroll = ScrollView()
        self.stock_list_view = MDList()
        scroll.add_widget(self.stock_list_view)
        layout.add_widget(scroll)

        self.tab_stock.add_widget(layout)

    def save_product(self, *args):
        name = self.input_prod_name.text.strip()
        qty = self.input_prod_qty.text.strip()
        price = self.input_prod_price.text.strip()

        if not name or not qty or not price:
            self.show_popup("Error", "Please fill in all product fields.")
            return

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, quantity FROM products WHERE LOWER(name) = LOWER(?)", (name,))
        row = cursor.fetchone()

        if row:
            p_id, old_qty = row
            new_qty = old_qty + int(qty)
            cursor.execute("UPDATE products SET quantity = ?, unit_price = ?, is_active = 1 WHERE id = ?", (new_qty, float(price), p_id))
            msg = f"Updated '{name}' stock from {old_qty} to {new_qty}."
        else:
            cursor.execute("INSERT INTO products (name, quantity, unit_price, is_active) VALUES (?, ?, ?, 1)", (name, int(qty), float(price)))
            msg = f"New product '{name}' added with stock {qty}."

        conn.commit()
        conn.close()

        self.input_prod_name.text = ""
        self.input_prod_qty.text = ""
        self.input_prod_price.text = ""

        self.show_popup("Success", msg)
        self.refresh_stock_list()

    def refresh_stock_list(self):
        self.stock_list_view.clear_widgets()
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, quantity, unit_price FROM products WHERE is_active = 1 ORDER BY name ASC")
        products = cursor.fetchall()
        conn.close()

        for p_id, p_name, qty, price in products:
            icon = "alert-circle" if qty <= 5 else "package-variant"
            item = TwoLineAvatarIconListItem(
                text=f"[ID: {p_id}] {p_name}",
                secondary_text=f"Stock: {qty} packs  |  Rate: ₹{price:.2f}"
            )
            item.add_widget(IconLeftWidget(icon=icon))
            self.stock_list_view.add_widget(item)

    # ---------------------------------------------------------------
    # 2. POS BILLING TAB LOGIC
    # ---------------------------------------------------------------
    def setup_pos_tab(self):
        layout = BoxLayout(orientation='vertical', padding=dp(12), spacing=dp(10))

        # Quick Add Card
        pos_card = MDCard(orientation='vertical', padding=dp(12), spacing=dp(8), size_hint_y=None, height=dp(230))
        pos_card.add_widget(MDLabel(text="Add to Invoice", font_style="H6", bold=True))

        self.pos_prod_id = MDTextField(hint_text="Product ID", input_filter="int")
        self.pos_qty = MDTextField(hint_text="Quantity", input_filter="int")
        self.pos_disc = MDTextField(hint_text="Discount (₹/Pack)", input_filter="float")

        add_cart_btn = MDRaisedButton(text="🛒 Add to Cart", on_release=self.add_to_cart)

        pos_card.add_widget(self.pos_prod_id)
        pos_card.add_widget(self.pos_qty)
        pos_card.add_widget(self.pos_disc)
        pos_card.add_widget(add_cart_btn)
        layout.add_widget(pos_card)

        # Cart View List
        scroll = ScrollView()
        self.cart_list_view = MDList()
        scroll.add_widget(self.cart_list_view)
        layout.add_widget(scroll)

        # Checkout Card
        checkout_card = MDCard(orientation='vertical', padding=dp(12), spacing=dp(8), size_hint_y=None, height=dp(180))
        self.lbl_cart_total = MDLabel(text="Cart Total: ₹0.00", font_style="Subtitle1", bold=True)
        
        self.pos_cust_name = MDTextField(hint_text="Customer Name (Required if Credit)")
        
        btn_layout = BoxLayout(spacing=dp(10))
        btn_cash = MDRaisedButton(text="Pay Cash", on_release=lambda x: self.checkout("Cash"))
        btn_credit = MDRaisedButton(text="Charge Credit", md_bg_color=(0.9, 0.4, 0.2, 1), on_release=lambda x: self.checkout("Due / Credit"))
        
        btn_layout.add_widget(btn_cash)
        btn_layout.add_widget(btn_credit)

        checkout_card.add_widget(self.lbl_cart_total)
        checkout_card.add_widget(self.pos_cust_name)
        checkout_card.add_widget(btn_layout)

        layout.add_widget(checkout_card)
        self.tab_pos.add_widget(layout)

    def add_to_cart(self, *args):
        p_id_str = self.pos_prod_id.text.strip()
        qty_str = self.pos_qty.text.strip()
        disc_str = self.pos_disc.text.strip() or "0"

        if not p_id_str or not qty_str:
            self.show_popup("Error", "Enter Product ID and Qty.")
            return

        p_id = int(p_id_str)
        qty = int(qty_str)
        disc = float(disc_str)

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT name, quantity, unit_price FROM products WHERE id = ? AND is_active = 1", (p_id,))
        prod = cursor.fetchone()
        conn.close()

        if not prod:
            self.show_popup("Error", f"Product ID {p_id} not found.")
            return

        p_name, stock, price = prod
        if qty > stock:
            self.show_popup("Stock Error", f"Only {stock} packs available in stock.")
            return

        net_amount = max(0.0, (qty * price) - (qty * disc))
        self.cart_items.append({
            'product_id': p_id,
            'name': p_name,
            'qty': qty,
            'unit_price': price,
            'disc_per_pack': disc,
            'net_amount': net_amount
        })

        self.pos_prod_id.text = ""
        self.pos_qty.text = ""
        self.pos_disc.text = ""
        self.refresh_cart_ui()

    def refresh_cart_ui(self):
        self.cart_list_view.clear_widgets()
        grand_total = 0.0

        for item in self.cart_items:
            grand_total += item['net_amount']
            li = TwoLineAvatarIconListItem(
                text=f"{item['name']} x {item['qty']} packs",
                secondary_text=f"Total: ₹{item['net_amount']:.2f} (Disc: ₹{item['disc_per_pack']}/pack)"
            )
            li.add_widget(IconLeftWidget(icon="cart-outline"))
            self.cart_list_view.add_widget(li)

        self.lbl_cart_total.text = f"Cart Total: ₹{grand_total:.2f}"

    def checkout(self, mode):
        if not self.cart_items:
            self.show_popup("Error", "Cart is empty.")
            return

        cust_name = self.pos_cust_name.text.strip()
        if mode == "Due / Credit" and not cust_name:
            self.show_popup("Error", "Customer name required for credit sales.")
            return

        conn = get_db_connection()
        cursor = conn.cursor()

        for item in self.cart_items:
            cursor.execute("UPDATE products SET quantity = quantity - ? WHERE id = ?", (item['qty'], item['product_id']))
            cursor.execute("""
                INSERT INTO sales (product_id, quantity_sold, discount_per_pack, total_discount, total_price, payment_status, customer_name)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (item['product_id'], item['qty'], item['disc_per_pack'], item['qty']*item['disc_per_pack'], item['net_amount'], mode, cust_name))

        conn.commit()
        conn.close()

        self.cart_items.clear()
        self.pos_cust_name.text = ""
        self.refresh_cart_ui()
        self.refresh_stock_list()
        self.refresh_credit_ledger()
        self.show_popup("Success", f"Invoice processed via {mode}!")

    # ---------------------------------------------------------------
    # 3. CREDIT LEDGER TAB LOGIC
    # ---------------------------------------------------------------
    def setup_credit_tab(self):
        layout = BoxLayout(orientation='vertical', padding=dp(12), spacing=dp(10))

        # Repayment Card
        pay_card = MDCard(orientation='vertical', padding=dp(12), spacing=dp(8), size_hint_y=None, height=dp(180))
        pay_card.add_widget(MDLabel(text="Record Due Repayment", font_style="H6", bold=True))

        self.credit_cust_name = MDTextField(hint_text="Customer Name")
        self.credit_repay_amt = MDTextField(hint_text="Repayment Amount (₹)", input_filter="float")

        repay_btn = MDRaisedButton(text="Record Repayment", on_release=self.record_repayment)

        pay_card.add_widget(self.credit_cust_name)
        pay_card.add_widget(self.credit_repay_amt)
        pay_card.add_widget(repay_btn)
        layout.add_widget(pay_card)

        # Active Dues List
        scroll = ScrollView()
        self.credit_list_view = MDList()
        scroll.add_widget(self.credit_list_view)
        layout.add_widget(scroll)

        self.tab_credit.add_widget(layout)

    def record_repayment(self, *args):
        cust = self.credit_cust_name.text.strip()
        amt_str = self.credit_repay_amt.text.strip()

        if not cust or not amt_str:
            self.show_popup("Error", "Enter customer name and repayment amount.")
            return

        amt = float(amt_str)
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("INSERT INTO credit_payments (customer_name, amount_paid) VALUES (?, ?)", (cust, amt))
        conn.commit()

        cursor.execute("SELECT SUM(total_price) FROM sales WHERE payment_status = 'Due / Credit' AND LOWER(customer_name) = LOWER(?)", (cust,))
        tot_due = cursor.fetchone()[0] or 0.0

        cursor.execute("SELECT SUM(amount_paid) FROM credit_payments WHERE LOWER(customer_name) = LOWER(?)", (cust,))
        tot_paid = cursor.fetchone()[0] or 0.0

        net = max(0.0, tot_due - tot_paid)
        conn.close()

        self.credit_cust_name.text = ""
        self.credit_repay_amt.text = ""
        self.refresh_credit_ledger()

        self.show_popup("Payment Recorded", f"Received ₹{amt:.2f} from {cust}.\nRemaining Due: ₹{net:.2f}")

    def refresh_credit_ledger(self):
        self.credit_list_view.clear_widgets()
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT DISTINCT customer_name FROM sales WHERE payment_status = 'Due / Credit' AND customer_name != ''")
        customers = [r[0] for r in cursor.fetchall()]

        for cust in customers:
            cursor.execute("SELECT SUM(total_price) FROM sales WHERE payment_status = 'Due / Credit' AND LOWER(customer_name) = LOWER(?)", (cust,))
            tot_due = cursor.fetchone()[0] or 0.0

            cursor.execute("SELECT SUM(amount_paid) FROM credit_payments WHERE LOWER(customer_name) = LOWER(?)", (cust,))
            tot_paid = cursor.fetchone()[0] or 0.0

            net_remaining = max(0.0, tot_due - tot_paid)

            if net_remaining > 0:
                item = TwoLineAvatarIconListItem(
                    text=f"Customer: {cust}",
                    secondary_text=f"Outstanding Balance: ₹{net_remaining:.2f} (Total Paid: ₹{tot_paid:.2f})"
                )
                item.add_widget(IconLeftWidget(icon="account-clock"))
                self.credit_list_view.add_widget(item)

        conn.close()

    def show_popup(self, title, text):
        if not self.dialog:
            self.dialog = MDDialog(
                title=title,
                text=text,
                buttons=[MDFlatButton(text="OK", on_release=lambda x: self.dialog.dismiss())]
            )
        else:
            self.dialog.title = title
            self.dialog.text = text
        self.dialog.open()

# -------------------------------------------------------------------
# ENTRY POINT
# -------------------------------------------------------------------
if __name__ == '__main__':
    FertilizerAndroidApp().run()