from fastapi import FastAPI, File, UploadFile, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
import os
import uuid
import time
from pathlib import Path
from pdf2docx import Converter
import shutil

# Initialize FastAPI app FIRST
app = FastAPI(title="PDF to Word Converter", description="Convert PDF files to Word documents")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configuration
UPLOAD_DIR = "uploads"
OUTPUT_DIR = "converted"
MAX_FILE_SIZE = 20 * 1024 * 1024  # 20MB limit

# Create directories if they don't exist
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

@app.get("/")
async def root():
    return {
        "message": "PDF to Word Converter API",
        "status": "active",
        "endpoints": {
            "convert": "/convert-pdf-to-word/ (POST)",
            "health": "/health (GET)"
        }
    }

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "upload_dir": os.path.exists(UPLOAD_DIR),
        "output_dir": os.path.exists(OUTPUT_DIR),
        "upload_dir_writable": os.access(UPLOAD_DIR, os.W_OK),
        "output_dir_writable": os.access(OUTPUT_DIR, os.W_OK)
    }

@app.post("/convert-pdf-to-word/")
async def convert_pdf_to_word(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...)
):
    """
    Convert a PDF file to Word document
    - Accepts PDF files only
    - Maximum file size: 20MB
    - Returns a DOCX file
    """
    # Validate file type
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(
            status_code=400, 
            detail="Only PDF files are allowed. Please upload a file with .pdf extension."
        )
    
    # Read file content
    try:
        contents = await file.read()
    except Exception as e:
        raise HTTPException(
            status_code=400, 
            detail=f"Error reading file: {str(e)}"
        )

    # Check file size
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=400, 
            detail=f"File too large. Maximum size is {MAX_FILE_SIZE//1024//1024}MB."
        )

    # Generate unique filename
    timestamp = int(time.time())
    unique_id = str(uuid.uuid4())[:8]
    base_filename = f"{timestamp}_{unique_id}"
    
    input_path = os.path.join(UPLOAD_DIR, f"{base_filename}.pdf")
    output_path = os.path.join(OUTPUT_DIR, f"{base_filename}.docx")
    
    # Save uploaded file
    try:
        with open(input_path, "wb") as f:
            f.write(contents)
        print(f"✓ File saved: {input_path} ({len(contents)} bytes)")
    except Exception as e:
        raise HTTPException(
            status_code=500, 
            detail=f"Error saving file: {str(e)}"
        )

    # Convert PDF to Word
    try:
        print(f"🔄 Converting: {file.filename}")
        
        # Initialize converter
        cv = Converter(input_path)
        
        # Convert all pages
        cv.convert(output_path, start=0, end=None)
        cv.close()
        
        # Verify output file
        if not os.path.exists(output_path):
            raise Exception("Output file was not created")
        
        file_size = os.path.getsize(output_path)
        if file_size == 0:
            raise Exception("Output file is empty")
        
        print(f"✓ Conversion successful: {output_path} ({file_size} bytes)")
        
    except Exception as e:
        # Clean up input file on error
        if os.path.exists(input_path):
            os.remove(input_path)
        raise HTTPException(
            status_code=500, 
            detail=f"Conversion error: {str(e)}"
        )

    # Cleanup function for background task
    def cleanup_files():
        """Remove temporary files after response is sent"""
        try:
            # Wait a bit to ensure file is sent
            time.sleep(5)
            
            # Remove input file
            if os.path.exists(input_path):
                os.remove(input_path)
                print(f"✓ Removed input file: {input_path}")
            
            # Remove output file
            if os.path.exists(output_path):
                os.remove(output_path)
                print(f"✓ Removed output file: {output_path}")
                
        except Exception as e:
            print(f"⚠️ Cleanup error: {e}")

    # Add cleanup task
    background_tasks.add_task(cleanup_files)

    # Return the converted file
    try:
        # Generate output filename (preserve original name but change extension)
        output_filename = file.filename.rsplit('.', 1)[0] + '.docx'
        
        return FileResponse(
            path=output_path,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename=output_filename,
            headers={
                "Content-Disposition": f"attachment; filename={output_filename}"
            }
        )
    except Exception as e:
        raise HTTPException(
            status_code=500, 
            detail=f"Error returning file: {str(e)}"
        )

# Error handler for 404
@app.exception_handler(404)
async def not_found_handler(request, exc):
    return {
        "error": "Endpoint not found",
        "available_endpoints": ["/", "/health", "/convert-pdf-to-word/"]
    }

if __name__ == "__main__":
    import uvicorn
    print("🚀 Starting PDF to Word Converter API...")
    print(f"📁 Upload directory: {UPLOAD_DIR}")
    print(f"📁 Output directory: {OUTPUT_DIR}")
    print(f"📊 Max file size: {MAX_FILE_SIZE//1024//1024}MB")
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)