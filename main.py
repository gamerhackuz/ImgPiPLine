from fastapi import FastAPI, UploadFile, File, BackgroundTasks, HTTPException
from fastapi.responses import FileResponse
import os, uuid, shutil
from PIL import Image
import sqlite3

app = FastAPI(title="Image Processing Pipeline")

UPLOAD_DIR, PROCESSED_DIR = "uploads", "processed"
for d in (UPLOAD_DIR, PROCESSED_DIR): os.makedirs(d, exist_ok=True)

DB = sqlite3.connect("jobs.db", check_same_thread=False)
DB.cursor().execute('''CREATE TABLE IF NOT EXISTS jobs
    (id TEXT PRIMARY KEY, status TEXT, filename TEXT, out_file TEXT, error TEXT)''')
DB.commit()

def process_job(job_id: str, in_path: str, out_path: str):
    c = DB.cursor()
    try:
        c.execute("UPDATE jobs SET status='processing' WHERE id=?", (job_id,))
        DB.commit()
        
        with Image.open(in_path) as img:
            if img.mode != "RGB": img = img.convert("RGB")
            img.thumbnail((800, 800))
            img.save(out_path, "JPEG", quality=85)
            
        c.execute("UPDATE jobs SET status='completed', out_file=? WHERE id=?", (os.path.basename(out_path), job_id))
        DB.commit()
    except Exception as e:
        c.execute("UPDATE jobs SET status='failed', error=? WHERE id=?", (str(e), job_id))
        DB.commit()

@app.post("/upload/")
async def upload(bg: BackgroundTasks, file: UploadFile = File(...)):
    if not file.content_type.startswith("image/"):
        raise HTTPException(400, "Faqat rasm fayllar qabul qilinadi")
        
    job_id = str(uuid.uuid4())
    in_path = os.path.join(UPLOAD_DIR, f"{job_id}_{file.filename}")
    out_path = os.path.join(PROCESSED_DIR, f"proc_{job_id}.jpg")
    
    with open(in_path, "wb") as f:
        shutil.copyfileobj(file.file, f)
        
    c = DB.cursor()
    c.execute("INSERT INTO jobs VALUES (?, 'pending', ?, NULL, NULL)", (job_id, file.filename))
    DB.commit()
    
    # ⚡ Fon vazifasi sifatida ishga tushirish
    bg.add_task(process_job, job_id, in_path, out_path)
    return {"job_id": job_id, "status": "pending", "message": "Ishga tushirildi"}

@app.get("/status/{job_id}")
def status(job_id: str):
    row = DB.cursor().execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row: raise HTTPException(404, "Job topilmadi")
    return dict(zip(["id","status","filename","out_file","error"], row))

@app.get("/download/{job_id}")
def download(job_id: str):
    row = DB.cursor().execute("SELECT status, out_file FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row or row[0] != "completed":
        raise HTTPException(404, "Hali tayyor emas yoki topilmadi")
    path = os.path.join(PROCESSED_DIR, row[1])
    if not os.path.exists(path): raise HTTPException(404, "Fayl yo'q")
    return FileResponse(path, media_type="image/jpeg", filename=f"processed_{job_id}.jpg")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
