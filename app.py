from flask import Flask, request, send_file, jsonify, redirect
from flask_cors import CORS
import os
import zipfile
import tempfile
import shutil
from werkzeug.utils import secure_filename
import pandas as pd
import pdfplumber
from pathlib import Path
import logging
from datetime import datetime
import traceback
import requests
import json

app = Flask(__name__)
app.secret_key = 'your-secret-key-change-this-in-production'

# Enable CORS with additional security headers
CORS(app, 
     origins=['https://flyberry-po-front.pages.dev'], 
     methods=['GET', 'POST', 'OPTIONS'],
     allow_headers=['Content-Type', 'Accept'],
     supports_credentials=True)

# Remove the HTTPS redirect as it might interfere with CORS
# @app.before_request
# def before_request():
#     if not request.is_secure:
#         url = request.url.replace('http://', 'https://', 1)
#         return redirect(url, code=301)

# Configuration
UPLOAD_FOLDER = 'uploads'
PROCESSED_FOLDER = 'processed'
ALLOWED_EXTENSIONS = {'pdf'}

# Cloudflare D1 Configuration
CLOUDFLARE_ACCOUNT_ID = 'e485452b9ca99856d12003de2921dbdc'
CLOUDFLARE_DB_ID = '1e71047d-2f34-400e-ae24-bcba68a94fc8'
CLOUDFLARE_API_TOKEN = 'hx3tRCU7PHIHLq82yUM07JyYJItUUkNK5IBBJ5I8'
CLOUDFLARE_D1_API_URL = f'https://api.cloudflare.com/client/v4/accounts/{CLOUDFLARE_ACCOUNT_ID}/d1/database/{CLOUDFLARE_DB_ID}/query'

# Ensure upload and processed directories exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(PROCESSED_FOLDER, exist_ok=True)

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def allowed_file(filename):
    """Check if file has allowed extension"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def extract_delivery_location(df):
    """Extract delivery location from the CSV data"""
    delivery_location = "Not Found"
    
    for index, row in df.iterrows():
        # Look for the delivery section
        first_col = str(row.iloc[0])
        if "Deliver / Service To" in first_col:
            # Extract the text between "Deliver / Service To :" and "Contact Person:"
            lines = first_col.split('\n')
            for i, line in enumerate(lines):
                if "Deliver / Service To" in line and i + 1 < len(lines):
                    # The delivery location is usually the next line
                    delivery_location = lines[i + 1].strip()
                    break
            break
    
    return delivery_location

def process_single_pdf(pdf_path, output_dir):
    """Process a single PDF file and extract table data"""
    try:
        logger.info(f"Processing PDF: {pdf_path}")
        
        # Extract table data using pdfplumber
        with pdfplumber.open(pdf_path) as pdf:
            page = pdf.pages[0]  # Only process first page
            
            # Extract tables
            tables = page.extract_tables()
            logger.info(f"Found {len(tables) if tables else 0} tables in PDF")
            
            if tables and len(tables) > 0:
                # Convert first table to DataFrame
                table = tables[0]
                logger.info(f"Table has {len(table)} rows")
                
                # Create DataFrame with proper handling
                if len(table) > 0:
                    # Use first row as header if it exists, otherwise create generic columns
                    if len(table) > 1:
                        df = pd.DataFrame(table[1:], columns=table[0])
                    else:
                        df = pd.DataFrame(table)
                    
                    # Add Table_Number column (like in original script)
                    df['Table_Number'] = 1
                    
                    # Generate output filename
                    pdf_name = Path(pdf_path).stem
                    table_file = os.path.join(output_dir, f"{pdf_name}_table_1.csv")
                    
                    # Save table data
                    df.to_csv(table_file, index=False, encoding='utf-8-sig')
                    logger.info(f"Saved table data to: {table_file}")
                    
                    return table_file
                else:
                    logger.warning(f"Table is empty in PDF: {pdf_path}")
                    return None
            else:
                logger.warning(f"No tables found in PDF: {pdf_path}")
                return None
        
    except Exception as e:
        logger.error(f"Error processing PDF {pdf_path}: {str(e)}")
        return None

def extract_line_items(table_file):
    """Extract line items from table CSV file"""
    try:
        logger.info(f"Extracting line items from: {table_file}")
        
        # Read the CSV file
        df = pd.read_csv(table_file)
        logger.info(f"CSV has {len(df)} rows and {len(df.columns)} columns")
        
        # Extract delivery location
        delivery_location = extract_delivery_location(df)
        logger.info(f"Extracted delivery location: {delivery_location}")
        
        # Extract PO number from filename
        po_match = Path(table_file).stem.replace('_table_1', '')
        logger.info(f"PO Number: {po_match}")
        
        line_items = []
        found_header = False
        
        for index, row in df.iterrows():
            # Look for the line that ends with "Total,1" (the header row)
            if pd.notna(row.iloc[-1]) and str(row.iloc[-1]) == '1' and any('Total' in str(cell) for cell in row.values if pd.notna(cell)):
                found_header = True
                logger.info(f"Found header at row {index}")
                continue
            
            # If we found the header, start collecting data
            if found_header:
                # Stop when we hit Sub-Total
                if pd.notna(row.iloc[0]) and 'Sub-Total' in str(row.iloc[0]):
                    logger.info(f"Found Sub-Total at row {index}, stopping extraction")
                    break
                
                # Check if this is a valid line item (starts with a number)
                first_col = str(row.iloc[0]).strip()
                if first_col.isdigit():
                    logger.info(f"Processing line item {first_col}")
                    
                    # This is a product line - extract it
                    item = {
                        'PO_Number': po_match,
                        'Deliver_To': delivery_location,
                        'Line_No': row.iloc[0],
                        'Item_Code': row.iloc[1], 
                        'Description': row.iloc[2],
                        'HSN_Code': row.iloc[3],
                        'UoM': row.iloc[4],
                        'Quantity': row.iloc[5],
                        'Delivery_Date': row.iloc[7] if len(row) > 7 else '',  # Skip empty column 6
                        'Unit_Price': row.iloc[8] if len(row) > 8 else '',
                        'Tax_Percent': row.iloc[9] if len(row) > 9 else '',
                        'Total_Amount': row.iloc[10] if len(row) > 10 else ''
                    }
                    
                    # Clean the data
                    for key, value in item.items():
                        if pd.isna(value):
                            item[key] = ''
                        else:
                            # Remove quotes and clean up
                            item[key] = str(value).replace('"', '').strip()
                    
                    line_items.append(item)
        
        logger.info(f"Extracted {len(line_items)} line items")
        return line_items
        
    except Exception as e:
        logger.error(f"Error extracting line items from {table_file}: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return []

def upload_to_cloudflare_d1(line_items):
    """Upload line items to Cloudflare D1 database"""
    try:
        headers = {
            'Authorization': f'Bearer {CLOUDFLARE_API_TOKEN}',
            'Content-Type': 'application/json'
        }
        
        uploaded_count = 0
        errors = []
        
        for item in line_items:
            try:
                # Prepare the SQL statement with proper data types
                sql = """
                INSERT OR REPLACE INTO purchase 
                (PO_Number, Deliver_To, Line_No, Item_Code, Description, HSN_Code, UoM, Quantity, Delivery_Date, Unit_Price, Tax_Percent, Total_Amount)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                
                # Clean and convert data types
                line_no = int(item['Line_No']) if str(item['Line_No']).isdigit() else 0
                quantity = int(float(str(item['Quantity']).replace(',', ''))) if str(item['Quantity']).replace(',', '').replace('.', '').isdigit() else 0
                
                # Clean monetary values
                unit_price = 0.0
                if item['Unit_Price']:
                    try:
                        unit_price = float(str(item['Unit_Price']).replace(',', '').replace('₹', '').strip())
                    except ValueError:
                        pass
                
                tax_percent = 0.0
                if item['Tax_Percent']:
                    try:
                        tax_percent = float(str(item['Tax_Percent']).replace('%', '').strip())
                    except ValueError:
                        pass
                
                total_amount = 0.0
                if item['Total_Amount']:
                    try:
                        total_amount = float(str(item['Total_Amount']).replace(',', '').replace('₹', '').strip())
                    except ValueError:
                        pass
                
                # Format delivery date - handle MM-Mon-YY format (e.g., 09-Sep-25)
                delivery_date = None
                delivery_date_raw = item.get('Delivery_Date', '')
                
                if delivery_date_raw and str(delivery_date_raw).strip():
                    try:
                        date_str = str(delivery_date_raw).strip()
                        
                        # Skip empty, NaN, or null values
                        if date_str and date_str.lower() not in ['', 'nan', 'null', 'none']:
                            # Handle MM-Mon-YY format (e.g., 09-Sep-25)
                            if '-' in date_str:
                                month_mapping = {
                                    'Jan': '01', 'Feb': '02', 'Mar': '03', 'Apr': '04',
                                    'May': '05', 'Jun': '06', 'Jul': '07', 'Aug': '08',
                                    'Sep': '09', 'Oct': '10', 'Nov': '11', 'Dec': '12'
                                }
                                parts = date_str.split('-')
                                if len(parts) == 3:
                                    day, month_name, year = parts
                                    if month_name in month_mapping:
                                        month = month_mapping[month_name]
                                        # Handle 2-digit years (assume 20xx)
                                        if len(year) == 2:
                                            year = '20' + year
                                        delivery_date = f"{year}-{month}-{day.zfill(2)}"
                    except Exception as e:
                        logger.error(f"Error parsing delivery date '{delivery_date_raw}': {str(e)}")
                        delivery_date = None
                
                # Validate the date format before using it
                if delivery_date:
                    try:
                        datetime.strptime(delivery_date, '%Y-%m-%d')
                    except ValueError:
                        logger.error(f"Invalid date format after conversion: '{delivery_date}', setting to None")
                        delivery_date = None
                
                params = [
                    str(item['PO_Number']),
                    str(item['Deliver_To']),
                    line_no,
                    str(item['Item_Code']),
                    str(item['Description']),
                    str(item['HSN_Code']),
                    str(item['UoM']),
                    quantity,
                    delivery_date,
                    unit_price,
                    tax_percent,
                    total_amount
                ]
                
                payload = {
                    'sql': sql,
                    'params': params
                }
                
                response = requests.post(CLOUDFLARE_D1_API_URL, headers=headers, json=payload)
                
                if response.status_code == 200:
                    uploaded_count += 1
                    logger.info(f"Successfully uploaded item: {item['PO_Number']}-{item['Line_No']}")
                else:
                    error_msg = f"Failed to upload {item['PO_Number']}-{item['Line_No']}: {response.status_code} - {response.text}"
                    errors.append(error_msg)
                    logger.error(error_msg)
                    
            except Exception as e:
                error_msg = f"Error uploading item {item['PO_Number']}-{item.get('Line_No', 'unknown')}: {str(e)}"
                errors.append(error_msg)
                logger.error(error_msg)
        
        return {
            'uploaded_count': uploaded_count,
            'total_items': len(line_items),
            'errors': errors
        }
        
    except Exception as e:
        logger.error(f"Error in upload_to_cloudflare_d1: {str(e)}")
        return {
            'uploaded_count': 0,
            'total_items': len(line_items),
            'errors': [f"Upload failed: {str(e)}"]
        }

@app.route('/', methods=['GET'])
def home():
    """Home endpoint"""
    return jsonify({
        'status': 'running',
        'message': 'PO Processing API is running',
        'endpoints': [
            '/health',
            '/api/upload',
            '/api/download/<session_id>',
            '/api/download_main/<session_id>',
            '/api/upload_to_d1/<session_id>'
        ]
    })

@app.route('/health', methods=['GET', 'OPTIONS'])
def health_check():
    """Health check endpoint"""
    if request.method == 'OPTIONS':
        # Handle preflight request
        response = jsonify({'status': 'preflight'})
        response.headers.add('Access-Control-Allow-Origin', 'https://flyberry-po-front.pages.dev')
        response.headers.add('Access-Control-Allow-Headers', 'Content-Type, Accept')
        response.headers.add('Access-Control-Allow-Methods', 'GET, OPTIONS')
        return response
    
    return jsonify({'status': 'healthy', 'message': 'PO Processing API is running'})

@app.route('/api/upload', methods=['POST'])
def upload_files():
    """Handle file upload and processing"""
    try:
        # Check if files exist
        if 'files' not in request.files:
            return jsonify({'error': 'No files uploaded'}), 400
        
        files = request.files.getlist('files')
        logger.info(f"Received {len(files)} files")
        
        if not files or all(file.filename == '' for file in files):
            return jsonify({'error': 'No files selected'}), 400
        
        # Create unique session directory
        session_id = datetime.now().strftime('%Y%m%d_%H%M%S')
        session_dir = os.path.join(PROCESSED_FOLDER, session_id)
        os.makedirs(session_dir, exist_ok=True)
        
        processed_files = 0
        all_line_items = []
        errors = []
        
        # Process each uploaded PDF
        for i, file in enumerate(files):
            if file and allowed_file(file.filename):
                try:
                    filename = secure_filename(file.filename)
                    pdf_path = os.path.join(session_dir, filename)
                    file.save(pdf_path)
                    
                    # Process PDF to extract table data
                    table_file = process_single_pdf(pdf_path, session_dir)
                    
                    if table_file:
                        # Extract line items
                        line_items = extract_line_items(table_file)
                        all_line_items.extend(line_items)
                        processed_files += 1
                        logger.info(f"Successfully processed {filename} - extracted {len(line_items)} items")
                    else:
                        errors.append(f"Failed to extract table from {filename}")
                        logger.warning(f"Failed to extract table from {filename}")
                except Exception as e:
                    errors.append(f"Error processing {file.filename}: {str(e)}")
                    logger.error(f"Error processing {file.filename}: {str(e)}")
            else:
                errors.append(f"Invalid file type: {file.filename}")
        
        if all_line_items:
            # Create combined CSV file
            combined_file = os.path.join(session_dir, 'All_PO_Items.csv')
            df_combined = pd.DataFrame(all_line_items)
            df_combined.to_csv(combined_file, index=False, encoding='utf-8-sig')
            
            # Create individual PO files
            for po_number, group in df_combined.groupby('PO_Number'):
                po_file = os.path.join(session_dir, f'PO_{po_number}_Items.csv')
                group.to_csv(po_file, index=False, encoding='utf-8-sig')
            
            # Calculate total value
            total_value = 0
            for item in all_line_items:
                if item['Total_Amount']:
                    try:
                        value_str = str(item['Total_Amount']).replace(',', '').replace('₹', '').replace(' ', '')
                        if value_str.replace('.', '').isdigit():
                            total_value += float(value_str)
                    except (ValueError, AttributeError):
                        pass
            
            response_data = {
                'success': True,
                'session_id': session_id,
                'processed_files': processed_files,
                'total_items': len(all_line_items),
                'total_value': total_value,
                'errors': errors
            }
            
            logger.info(f"Successfully processed {processed_files} files with {len(all_line_items)} items")
            return jsonify(response_data)
        else:
            return jsonify({
                'error': f'No line items extracted from {processed_files} processed files. Please check that the PDFs have the expected Purchase Order format.',
                'processed_files': processed_files,
                'errors': errors
            }), 400
            
    except Exception as e:
        logger.error(f"Error processing files: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({'error': f'Error processing files: {str(e)}'}), 500

@app.route('/api/download/<session_id>')
def download_results(session_id):
    """Download processed results as ZIP file"""
    try:
        session_dir = os.path.join(PROCESSED_FOLDER, session_id)
        
        if not os.path.exists(session_dir):
            return jsonify({'error': 'Session not found or expired'}), 404
        
        # Create ZIP file with all CSV files
        zip_path = os.path.join(session_dir, 'po_results.zip')
        
        with zipfile.ZipFile(zip_path, 'w') as zipf:
            for file in os.listdir(session_dir):
                if file.endswith('.csv'):
                    zipf.write(os.path.join(session_dir, file), file)
        
        return send_file(zip_path, as_attachment=True, download_name=f'po_results_{session_id}.zip')
    except Exception as e:
        logger.error(f"Error creating download: {str(e)}")
        return jsonify({'error': 'Error creating download'}), 500

@app.route('/api/download_main/<session_id>')
def download_main_file(session_id):
    """Download just the main combined CSV file"""
    try:
        session_dir = os.path.join(PROCESSED_FOLDER, session_id)
        main_file = os.path.join(session_dir, 'All_PO_Items.csv')
        
        if not os.path.exists(main_file):
            return jsonify({'error': 'File not found'}), 404
        
        return send_file(main_file, as_attachment=True, download_name='All_PO_Items.csv')
    except Exception as e:
        logger.error(f"Error downloading main file: {str(e)}")
        return jsonify({'error': 'Error downloading file'}), 500

@app.route('/api/upload_to_d1/<session_id>', methods=['POST'])
def upload_to_d1(session_id):
    """Upload processed data to Cloudflare D1 database"""
    try:
        session_dir = os.path.join(PROCESSED_FOLDER, session_id)
        main_file = os.path.join(session_dir, 'All_PO_Items.csv')
        
        if not os.path.exists(main_file):
            return jsonify({'error': 'Session data not found'}), 404
        
        # Read the CSV data
        df = pd.read_csv(main_file)
        line_items = df.to_dict('records')
        
        logger.info(f"Starting D1 upload for session {session_id} with {len(line_items)} items")
        
        # Upload to Cloudflare D1
        result = upload_to_cloudflare_d1(line_items)
        
        if result['uploaded_count'] > 0:
            response_data = {
                'success': True,
                'uploaded_count': result['uploaded_count'],
                'total_items': result['total_items'],
                'errors': result['errors']
            }
            logger.info(f"D1 upload completed: {result['uploaded_count']}/{result['total_items']} items uploaded")
        else:
            response_data = {
                'success': False,
                'uploaded_count': 0,
                'total_items': result['total_items'],
                'errors': result['errors'],
                'message': 'No items were uploaded to database'
            }
        
        return jsonify(response_data)
        
    except Exception as e:
        logger.error(f"Error in upload_to_d1: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({
            'error': f'Error uploading to database: {str(e)}',
            'success': False
        }), 500

@app.route('/api/generate_excel_report', methods=['POST'])
def generate_excel_report():
    """Generate Excel report from database data"""
    try:
        from generate_excel_report import ExcelReportGenerator
        
        generator = ExcelReportGenerator()
        report_path = generator.generate_report()
        
        if report_path and os.path.exists(report_path):
            # Send the file as download
            return send_file(report_path, as_attachment=True, download_name=os.path.basename(report_path))
        else:
            return jsonify({
                'error': 'Failed to generate Excel report',
                'success': False
            }), 500
            
    except Exception as e:
        logger.error(f"Error generating Excel report: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({
            'error': f'Error generating Excel report: {str(e)}',
            'success': False
        }), 500

@app.route('/api/query_database', methods=['POST'])
def query_database():
    """Execute custom SQL query on Cloudflare D1 database"""
    try:
        data = request.get_json()
        sql = data.get('sql', '')
        
        if not sql:
            return jsonify({'error': 'No SQL query provided', 'success': False}), 400
        
        # Basic SQL injection protection
        allowed_commands = ['SELECT', 'select']
        if not any(sql.strip().startswith(cmd) for cmd in allowed_commands):
            return jsonify({'error': 'Only SELECT queries are allowed', 'success': False}), 400
        
        headers = {
            'Authorization': f'Bearer {CLOUDFLARE_API_TOKEN}',
            'Content-Type': 'application/json'
        }
        
        payload = {'sql': sql}
        response = requests.post(CLOUDFLARE_D1_API_URL, headers=headers, json=payload)
        
        if response.status_code == 200:
            result = response.json()
            if result.get('success') and result.get('result'):
                rows = result['result'][0].get('results', [])
                logger.info(f"Database query executed successfully: {len(rows)} records returned")
                return jsonify({
                    'success': True,
                    'data': rows,
                    'count': len(rows)
                })
            else:
                return jsonify({
                    'error': 'No results returned from database',
                    'success': False
                }), 404
        else:
            logger.error(f"Database query failed: {response.status_code} - {response.text}")
            return jsonify({
                'error': f'Database query failed: {response.text}',
                'success': False
            }), 500
            
    except Exception as e:
        logger.error(f"Error in query_database: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({
            'error': f'Error executing query: {str(e)}',
            'success': False
        }), 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=False, host='0.0.0.0', port=port)