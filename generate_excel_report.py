"""
Excel Report Generator for PO Data
Reads data from Cloudflare D1 database and creates comprehensive Excel reports
"""

import requests
import pandas as pd
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink
from datetime import datetime, timedelta
import json
import os
from typing import List, Dict, Any

# Cloudflare D1 Configuration
CLOUDFLARE_ACCOUNT_ID = 'e485452b9ca99856d12003de2921dbdc'
CLOUDFLARE_DB_ID = '1e71047d-2f34-400e-ae24-bcba68a94fc8'
CLOUDFLARE_API_TOKEN = 'hx3tRCU7PHIHLq82yUM07JyYJItUUkNK5IBBJ5I8'
CLOUDFLARE_D1_API_URL = f'https://api.cloudflare.com/client/v4/accounts/{CLOUDFLARE_ACCOUNT_ID}/d1/database/{CLOUDFLARE_DB_ID}/query'

class ExcelReportGenerator:
    def __init__(self):
        self.headers = {
            'Authorization': f'Bearer {CLOUDFLARE_API_TOKEN}',
            'Content-Type': 'application/json'
        }
        self.data = None
        self.workbook = None
        
    def fetch_data_from_db(self) -> pd.DataFrame:
        """Fetch all data from Cloudflare D1 database"""
        try:
            sql = """
            SELECT 
                PO_Number,
                Deliver_To as Site,
                Line_No,
                Item_Code as SKU,
                Description as Product,
                HSN_Code,
                UoM,
                Quantity as Qty,
                Delivery_Date as DeliveryDate,
                Unit_Price,
                Tax_Percent,
                Total_Amount
            FROM purchase 
            ORDER BY PO_Number, Line_No
            """
            
            payload = {'sql': sql}
            response = requests.post(CLOUDFLARE_D1_API_URL, headers=self.headers, json=payload)
            
            if response.status_code == 200:
                result = response.json()
                if result.get('success') and result.get('result'):
                    rows = result['result'][0]['results']
                    df = pd.DataFrame(rows)
                    
                    # Convert data types
                    if not df.empty:
                        df['Qty'] = pd.to_numeric(df['Qty'], errors='coerce').fillna(0)
                        df['Unit_Price'] = pd.to_numeric(df['Unit_Price'], errors='coerce').fillna(0.0)
                        df['Tax_Percent'] = pd.to_numeric(df['Tax_Percent'], errors='coerce').fillna(0.0)
                        df['Total_Amount'] = pd.to_numeric(df['Total_Amount'], errors='coerce').fillna(0.0)
                        
                        # Convert delivery dates
                        df['DeliveryDate'] = pd.to_datetime(df['DeliveryDate'], errors='coerce')
                        
                    print(f"✅ Fetched {len(df)} records from database")
                    return df
                else:
                    print("❌ No data found in database")
                    return pd.DataFrame()
            else:
                print(f"❌ Database query failed: {response.status_code} - {response.text}")
                return pd.DataFrame()
                
        except Exception as e:
            print(f"❌ Error fetching data: {str(e)}")
            return pd.DataFrame()
    
    def get_september_dates(self, year=2025) -> List[datetime]:
        """Get all dates in September 2025"""
        dates = []
        start_date = datetime(year, 9, 1)
        
        # Get all days in September
        current_date = start_date
        while current_date.month == 9:
            dates.append(current_date)
            current_date += timedelta(days=1)
        
        return dates
    
    def format_worksheet_headers(self, ws, headers: List[str]):
        """Apply formatting to worksheet headers"""
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
        header_alignment = Alignment(horizontal="center", vertical="center")
        border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = border
    
    def auto_adjust_columns(self, ws):
        """Auto-adjust column widths"""
        for column in ws.columns:
            max_length = 0
            column_letter = get_column_letter(column[0].column)
            
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            
            adjusted_width = min(max_length + 2, 50)  # Cap at 50
            ws.column_dimensions[column_letter].width = adjusted_width
    
    def format_data_cells(self, ws, start_row=2):
        """Apply formatting to data cells"""
        for row in ws.iter_rows(min_row=start_row):
            for cell in row:
                if cell.column_letter in ['H']:  # Qty column
                    cell.alignment = Alignment(horizontal="right")
                elif cell.column_letter in ['J', 'L']:  # Unit_Price, Total_Amount columns
                    cell.alignment = Alignment(horizontal="right")
                    cell.number_format = '#,##0.00'
                elif cell.column_letter == 'K':  # Tax_Percent column
                    cell.alignment = Alignment(horizontal="right")
                    cell.number_format = '0.00%'
    
    def create_raw_data_sheet(self):
        """Create RawData sheet with all records"""
        ws = self.workbook.create_sheet("RawData")
        
        # Convert DataFrame to list for openpyxl
        headers = list(self.data.columns)
        self.format_worksheet_headers(ws, headers)
        
        # Add data
        for idx, row in self.data.iterrows():
            for col, value in enumerate(row, 1):
                ws.cell(row=idx+2, column=col, value=value)
        
        self.format_data_cells(ws)
        self.auto_adjust_columns(ws)
        print("✅ Created RawData sheet")
    
    def create_sept_filtered_sheet(self):
        """Create Sept_Filtered sheet with September 2025 data"""
        sept_data = self.data[
            (self.data['DeliveryDate'].dt.month == 9) & 
            (self.data['DeliveryDate'].dt.year == 2025)
        ].copy()
        
        if sept_data.empty:
            print("⚠️ No September 2025 data found")
            return
        
        # Add Date and Date_str columns
        sept_data['Date'] = sept_data['DeliveryDate'].dt.date
        sept_data['Date_str'] = sept_data['DeliveryDate'].dt.strftime('%Y-%m-%d')
        
        ws = self.workbook.create_sheet("Sept_Filtered")
        headers = list(sept_data.columns)
        self.format_worksheet_headers(ws, headers)
        
        # Add data
        for idx, row in sept_data.iterrows():
            for col, value in enumerate(row, 1):
                ws.cell(row=len(sept_data)-idx+1, column=col, value=value)
        
        self.format_data_cells(ws)
        self.auto_adjust_columns(ws)
        print(f"✅ Created Sept_Filtered sheet with {len(sept_data)} records")
    
    def create_products_by_date_sheet(self):
        """Create Products_by_Date pivot sheet"""
        sept_data = self.data[
            (self.data['DeliveryDate'].dt.month == 9) & 
            (self.data['DeliveryDate'].dt.year == 2025)
        ]
        
        if sept_data.empty:
            return
        
        ws = self.workbook.create_sheet("Products_by_Date")
        
        # Create date columns (Sep-03 to Sep-30)
        september_dates = self.get_september_dates(2025)
        date_cols = [f"Sep-{date.strftime('%d')}" for date in september_dates[2:]]  # Start from Sep-03
        
        # Get unique products
        products = sept_data['Product'].unique()
        
        # Create headers
        headers = ['Product'] + date_cols + ['Total_Qty', 'Total_Amount']
        self.format_worksheet_headers(ws, headers)
        
        # Create pivot data
        for row_idx, product in enumerate(products, 2):
            ws.cell(row=row_idx, column=1, value=product)
            
            total_qty = 0
            total_amount = 0
            
            for col_idx, date_col in enumerate(date_cols, 2):
                # Extract day number from date_col (Sep-03 -> 3)
                day = int(date_col.split('-')[1])
                date_filter = (sept_data['Product'] == product) & (sept_data['DeliveryDate'].dt.day == day)
                
                qty_sum = sept_data[date_filter]['Qty'].sum()
                amount_sum = sept_data[date_filter]['Total_Amount'].sum()
                
                ws.cell(row=row_idx, column=col_idx, value=f"{qty_sum} | ₹{amount_sum:.2f}")
                
                total_qty += qty_sum
                total_amount += amount_sum
            
            # Add totals
            ws.cell(row=row_idx, column=len(date_cols)+2, value=total_qty)
            ws.cell(row=row_idx, column=len(date_cols)+3, value=total_amount)
        
        self.format_data_cells(ws)
        self.auto_adjust_columns(ws)
        print("✅ Created Products_by_Date sheet")
    
    def create_date_by_site_sheet(self):
        """Create Date_by_Site pivot sheet"""
        sept_data = self.data[
            (self.data['DeliveryDate'].dt.month == 9) & 
            (self.data['DeliveryDate'].dt.year == 2025)
        ]
        
        if sept_data.empty:
            return
        
        ws = self.workbook.create_sheet("Date_by_Site")
        
        # Get unique sites
        sites = sept_data['Site'].unique()
        
        # Create headers
        headers = ['Date'] + list(sites) + ['Total_Qty', 'Total_Amount']
        self.format_worksheet_headers(ws, headers)
        
        # Get September dates (Sep-03 to Sep-30)
        september_dates = self.get_september_dates(2025)[2:]  # Start from Sep-03
        
        for row_idx, date in enumerate(september_dates, 2):
            ws.cell(row=row_idx, column=1, value=f"Sep-{date.strftime('%d')}")
            
            total_qty = 0
            total_amount = 0
            
            for col_idx, site in enumerate(sites, 2):
                date_site_filter = (sept_data['DeliveryDate'].dt.date == date.date()) & (sept_data['Site'] == site)
                
                qty_sum = sept_data[date_site_filter]['Qty'].sum()
                amount_sum = sept_data[date_site_filter]['Total_Amount'].sum()
                
                ws.cell(row=row_idx, column=col_idx, value=f"{qty_sum} | ₹{amount_sum:.2f}")
                
                total_qty += qty_sum
                total_amount += amount_sum
            
            # Add totals
            ws.cell(row=row_idx, column=len(sites)+2, value=total_qty)
            ws.cell(row=row_idx, column=len(sites)+3, value=total_amount)
        
        self.format_data_cells(ws)
        self.auto_adjust_columns(ws)
        print("✅ Created Date_by_Site sheet")
    
    def create_index_sheet(self):
        """Create Index sheet with links to daily sheets"""
        ws = self.workbook.create_sheet("Index", 0)  # Insert at beginning
        
        self.format_worksheet_headers(ws, ['Date', 'Sheet Link', 'Total Items', 'Total Value'])
        
        september_dates = self.get_september_dates(2025)[2:]  # Start from Sep-03
        sept_data = self.data[
            (self.data['DeliveryDate'].dt.month == 9) & 
            (self.data['DeliveryDate'].dt.year == 2025)
        ]
        
        for row_idx, date in enumerate(september_dates, 2):
            date_str = f"Sep-{date.strftime('%d')}"
            
            # Calculate totals for this date
            date_filter = sept_data['DeliveryDate'].dt.date == date.date()
            total_items = sept_data[date_filter]['Qty'].sum()
            total_value = sept_data[date_filter]['Total_Amount'].sum()
            
            ws.cell(row=row_idx, column=1, value=date_str)
            
            # Create hyperlink to daily sheet
            link_cell = ws.cell(row=row_idx, column=2, value=f"Go to {date_str}")
            link_cell.hyperlink = f"#{date_str}!A1"
            link_cell.font = Font(color="0000FF", underline="single")
            
            ws.cell(row=row_idx, column=3, value=total_items)
            ws.cell(row=row_idx, column=4, value=total_value)
        
        self.format_data_cells(ws)
        self.auto_adjust_columns(ws)
        print("✅ Created Index sheet")
    
    def create_daily_sheets(self):
        """Create individual daily sheets (Sep-03 to Sep-30)"""
        september_dates = self.get_september_dates(2025)[2:]  # Start from Sep-03
        sept_data = self.data[
            (self.data['DeliveryDate'].dt.month == 9) & 
            (self.data['DeliveryDate'].dt.year == 2025)
        ]
        
        for date in september_dates:
            date_str = f"Sep-{date.strftime('%d')}"
            day_data = sept_data[sept_data['DeliveryDate'].dt.date == date.date()]
            
            if day_data.empty:
                continue
            
            ws = self.workbook.create_sheet(date_str)
            
            # Table 1: Product & Site details
            current_row = 1
            ws.cell(row=current_row, column=1, value=f"Product & Site Details - {date_str}")
            ws.cell(row=current_row, column=1).font = Font(bold=True, size=14)
            current_row += 2
            
            headers1 = ['Product', 'Site', 'Qty', 'Unit_Price', 'Total_Amount']
            self.format_worksheet_headers(ws, headers1)
            current_row += 1
            
            for _, row in day_data.iterrows():
                for col, header in enumerate(headers1, 1):
                    if header == 'Product':
                        value = row['Product']
                    elif header == 'Site':
                        value = row['Site']
                    elif header == 'Qty':
                        value = row['Qty']
                    elif header == 'Unit_Price':
                        value = row['Unit_Price']
                    elif header == 'Total_Amount':
                        value = row['Total_Amount']
                    
                    ws.cell(row=current_row, column=col, value=value)
                current_row += 1
            
            current_row += 2
            
            # Table 2: Site totals
            ws.cell(row=current_row, column=1, value="Site Totals")
            ws.cell(row=current_row, column=1).font = Font(bold=True, size=12)
            current_row += 1
            
            site_headers = ['Site', 'Total_Qty', 'Total_Amount']
            for col, header in enumerate(site_headers, 1):
                cell = ws.cell(row=current_row, column=col, value=header)
                cell.font = Font(bold=True)
            current_row += 1
            
            site_totals = day_data.groupby('Site').agg({'Qty': 'sum', 'Total_Amount': 'sum'}).reset_index()
            for _, row in site_totals.iterrows():
                ws.cell(row=current_row, column=1, value=row['Site'])
                ws.cell(row=current_row, column=2, value=row['Qty'])
                ws.cell(row=current_row, column=3, value=row['Total_Amount'])
                current_row += 1
            
            current_row += 2
            
            # Table 3: Product totals
            ws.cell(row=current_row, column=1, value="Product Totals")
            ws.cell(row=current_row, column=1).font = Font(bold=True, size=12)
            current_row += 1
            
            product_headers = ['Product', 'Total_Qty', 'Total_Amount']
            for col, header in enumerate(product_headers, 1):
                cell = ws.cell(row=current_row, column=col, value=header)
                cell.font = Font(bold=True)
            current_row += 1
            
            product_totals = day_data.groupby('Product').agg({'Qty': 'sum', 'Total_Amount': 'sum'}).reset_index()
            for _, row in product_totals.iterrows():
                ws.cell(row=current_row, column=1, value=row['Product'])
                ws.cell(row=current_row, column=2, value=row['Qty'])
                ws.cell(row=current_row, column=3, value=row['Total_Amount'])
                current_row += 1
            
            self.auto_adjust_columns(ws)
        
        print(f"✅ Created {len([d for d in september_dates if not sept_data[sept_data['DeliveryDate'].dt.date == d.date()].empty])} daily sheets")
    
    def generate_report(self, filename: str = None) -> str:
        """Generate complete Excel report"""
        if filename is None:
            filename = f"PO_Report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        
        print("🔄 Fetching data from database...")
        self.data = self.fetch_data_from_db()
        
        if self.data.empty:
            print("❌ No data available for report generation")
            return None
        
        print("🔄 Creating Excel workbook...")
        self.workbook = openpyxl.Workbook()
        
        # Remove default sheet
        self.workbook.remove(self.workbook.active)
        
        # Create all sheets
        print("🔄 Creating sheets...")
        self.create_index_sheet()
        self.create_raw_data_sheet()
        self.create_sept_filtered_sheet()
        self.create_products_by_date_sheet()
        self.create_date_by_site_sheet()
        self.create_daily_sheets()
        
        # Save workbook
        filepath = os.path.join(os.getcwd(), filename)
        self.workbook.save(filepath)
        
        print(f"✅ Excel report generated successfully: {filepath}")
        return filepath

def main():
    """Main function to generate report"""
    generator = ExcelReportGenerator()
    report_path = generator.generate_report()
    
    if report_path:
        print(f"\n🎉 Report generated successfully!")
        print(f"📁 File location: {report_path}")
        print(f"📊 Open the file to view your comprehensive PO data analysis")
    else:
        print("\n❌ Report generation failed")

if __name__ == "__main__":
    main()