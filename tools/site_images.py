"""Landing page images from tools/site_shots.js (demo data only): python3 tools/site_images.py <shots dir>. Needs Pillow."""
import os, sys
from PIL import Image

src, out = sys.argv[1], os.path.join(os.path.dirname(__file__), '..', 'site', 'img')
os.makedirs(out, exist_ok=True)
for name in ('home', 'plan', 'bills', 'savings', 'review', 'two'):
    im = Image.open(os.path.join(src, name + '.png')).convert('RGB')
    im.resize((600, round(im.height * 600 / im.width)), Image.LANCZOS).save(os.path.join(out, name + '.webp'), quality=78, method=6)
print(sum(os.path.getsize(os.path.join(out, f)) for f in os.listdir(out)) // 1024, 'KB of images')
