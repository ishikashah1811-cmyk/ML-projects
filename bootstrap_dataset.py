import os
import pandas as pd
from datetime import datetime
from PIL import Image, ImageDraw

# Define storage directory
STORAGE_DIR = "app_storage"
DB_FILE = os.path.join(STORAGE_DIR, "database.csv")

if not os.path.exists(STORAGE_DIR):
    os.makedirs(STORAGE_DIR)

# 1. Define 5 perfect synthetic rows matching your new BLIP + Grounded Groq pipeline
synthetic_data = [
    {
        "keywords": "a person sitting at a desk with a laptop in an office",
        "paragraph": "A person is sitting comfortably at a modern office desk, focusing on a laptop screen. The workspace is neatly arranged with a notebook and a coffee mug nearby. The surrounding cubicles are quiet, creating a productive and calm environment for work.",
        "color": (100, 149, 237) # Cornflower Blue
    },
    {
        "keywords": "a group of people working in a conference room",
        "paragraph": "Several colleagues are gathered around a wooden conference table inside a well-lit meeting space. One individual is pointing at a presentation on a monitor, while others take notes. The atmosphere is collaborative and professional.",
        "color": (46, 139, 87) # Sea Green
    },
    {
        "keywords": "a computer monitor on a desk with a keyboard",
        "paragraph": "A large desktop monitor sits in the center of a clean workspace booth, displaying lines of code. A sleek mechanical keyboard and a mouse sit directly in front of it. Sticky notes are attached to the partition wall for quick reminders.",
        "color": (220, 20, 60) # Crimson
    },
    {
        "keywords": "a student studying with books in a library booth",
        "paragraph": "A student is seen from behind, studying diligently inside a private library stall. Open textbooks and highlighted papers are scattered across the desk surface. The soft overhead lighting highlights a scene of deep academic focus.",
        "color": (218, 165, 32) # Goldenrod
    },
    {
        "keywords": "an empty office chair near a window",
        "paragraph": "An ergonomic blue office chair sits empty behind an office desk during a quiet afternoon break. The background features window blinds filtering soft daylight into the corporate workspace. The room appears peaceful and unoccupied.",
        "color": (147, 112, 219) # Medium Purple
    }
]

# 2. Generate fake placeholder image files so PyTorch has actual pixels to look at
rows_to_add = []
print("⚡ Bootstrapping your AI Training Lab Dataset...")

for i, entry in enumerate(synthetic_data):
    timestamp = datetime.now().strftime(f"%Y%m%d_%H%M%S_{i}")
    img_name = f"upload_{timestamp}.jpg"
    img_path = os.path.join(STORAGE_DIR, img_name)
    
    # Create a solid-colored 300x300 image to represent different visual scenes
    img = Image.new('RGB', (300, 300), color=entry["color"])
    draw = ImageDraw.Draw(img)
    draw.text((20, 140), f"Office Scene Example {i+1}", fill=(255, 255, 255))
    img.save(img_path)
    
    # Build the ledger row
    rows_to_add.append({
        "saved_image_path": img_path,
        "extracted_keywords": entry["keywords"],
        "ai_generated_paragraph": entry["paragraph"],
        "timestamp": timestamp
    })
    print(f"✅ Generated placeholder photo: {img_path}")

# 3. Save or append to the master CSV ledger
new_df = pd.DataFrame(rows_to_add)
if not os.path.exists(DB_FILE):
    new_df.to_csv(DB_FILE, index=False)
else:
    new_df.to_csv(DB_FILE, mode='a', header=False, index=False)

print(f"🎉 Success! 5 training pairs have been successfully injected into {DB_FILE}!")