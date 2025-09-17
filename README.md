# Backend API for PO Processing Tool

Flask-based REST API for processing Purchase Order PDFs and extracting structured data.

## Features

- **PDF Processing**: Extract tables from PO PDFs using pdfplumber
- **Data Extraction**: Parse line items, delivery locations, and pricing
- **CSV Generation**: Create structured CSV files for analysis
- **File Downloads**: Serve processed files via REST endpoints
- **CORS Support**: Allow cross-origin requests from frontend

## API Endpoints

### Health Check
```
GET /health
Response: {"status": "healthy", "message": "PO Processing API is running"}
```

### Upload and Process PDFs
```
POST /api/upload
Content-Type: multipart/form-data
Body: files[] (PDF files)

Success Response (200):
{
  "success": true,
  "session_id": "20250913_143022",
  "processed_files": 3,
  "total_items": 45,
  "total_value": 125000.50,
  "errors": []
}

Error Response (400/500):
{
  "error": "Error message",
  "processed_files": 0,
  "errors": ["Individual error messages"]
}
```

### Download All Results (ZIP)
```
GET /api/download/<session_id>
Response: ZIP file containing all CSV files
```

### Download Main CSV File
```
GET /api/download_main/<session_id>
Response: All_PO_Items.csv file
```

## Local Development

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Run the server:
   ```bash
   python app.py
   ```

3. API will be available at `http://localhost:5000`

## Deployment to Railway

See `railway-deployment.md` for detailed deployment instructions.

## Dependencies

- **Flask 2.3.3**: Web framework
- **Flask-CORS 4.0.0**: Cross-origin request support
- **pandas**: Data manipulation and CSV generation
- **pdfplumber**: PDF table extraction
- **gunicorn**: Production WSGI server

## File Processing

The API processes PDFs through these steps:

1. **Upload**: Receive PDF files via multipart form data
2. **Table Extraction**: Use pdfplumber to extract table data from first page
3. **Data Parsing**: Parse line items, delivery locations, and pricing information
4. **CSV Generation**: Create structured CSV files
5. **File Storage**: Store results in session-specific directories
6. **Response**: Return processing statistics and session ID

## Data Structure

Extracted CSV files contain these columns:

- `PO_Number`: Purchase order identifier
- `Deliver_To`: Delivery location
- `Line_No`: Line item number
- `Item_Code`: Product/service code
- `Description`: Item description
- `HSN_Code`: HSN classification code
- `UoM`: Unit of measurement
- `Quantity`: Order quantity
- `Delivery_Date`: Expected delivery date
- `Unit_Price`: Price per unit
- `Tax_Percent`: Tax percentage
- `Total_Amount`: Line item total

## Error Handling

The API includes comprehensive error handling for:

- Invalid file types
- PDF parsing errors
- Data extraction failures
- File system issues
- Session management

## Security Considerations

- File uploads are restricted to PDF format only
- Filenames are sanitized using Werkzeug's secure_filename
- Session directories are isolated
- Temporary file cleanup (consider implementing)

## Performance Notes

- Processes PDFs synchronously (consider async for production)
- Memory usage scales with PDF size and complexity
- File storage is local (consider cloud storage for production)
- Default timeout is 300 seconds for large files