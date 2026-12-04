"""
python manage.py seed_demo

Creates clearly-labelled DEMO accounts and DEMO listings so the web portal
and the mobile app have something to show. Nothing here is real data:

* photos are generated green placeholder images with the words "DEMO PHOTO"
* grades are entered as MANUAL grades (source="manual"), never as AI output
* every batch note starts with "[DEMO DATA]"

Safe to run more than once.
"""
import io
import os
import uuid
from datetime import timedelta

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

from accounts.models import AgentProfile, User
from crops.grading import set_manual_grade
from crops.models import CropBatch, CropPhoto
from marketplace.services import publish_batch

DEMO_BATCHES = [
    # crop, region, kg, price/kg, grade, days since harvest, lat, lon
    ("Tomato", "Bogura", "850.00", "42.00", "A", 2, "24.848100", "89.373000"),
    ("Potato", "Munshiganj", "2400.00", "24.50", "A", 6, "23.542200", "90.530500"),
    ("Rice", "Dinajpur", "5000.00", "58.00", "B", 12, "25.627900", "88.633200"),
    ("Eggplant", "Jashore", "600.00", "35.00", "B", 1, "23.166400", "89.208100"),
    ("Chili", "Bogura", "320.00", "110.00", "A", 3, "24.851000", "89.369000"),
    ("Mango", "Rajshahi", "1500.00", "95.00", "A", 4, "24.374500", "88.604200"),
]


def placeholder_photo(crop: str) -> ContentFile:
    image = Image.new("RGB", (640, 480), (46, 125, 50))
    draw = ImageDraw.Draw(image)
    draw.rectangle([20, 20, 620, 460], outline=(255, 255, 255), width=4)
    big, small = ImageFont.load_default(size=44), ImageFont.load_default(size=22)
    draw.text((320, 200), f"DEMO PHOTO - {crop}", fill=(255, 255, 255), font=big, anchor="mm")
    draw.text((320, 260), "Placeholder, not a real crop photograph", fill=(255, 255, 255), font=small, anchor="mm")
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=85)
    return ContentFile(buffer.getvalue(), name="demo.jpg")


class Command(BaseCommand):
    help = "Create demo users and demo marketplace listings (clearly labelled as demo data)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--password", default=os.environ.get("DEMO_PASSWORD", "AgriDemo#2026"),
            help="Password for the three demo accounts (default: AgriDemo#2026 or $DEMO_PASSWORD).",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        password = options["password"]

        def user(username, role, full_name, **extra):
            obj, created = User.objects.get_or_create(
                username=username, defaults={"role": role, "full_name": full_name, **extra}
            )
            if created:
                obj.set_password(password)
                obj.save()
            return obj

        admin = user("demo_admin", "admin", "Demo Administrator", is_staff=True, is_superuser=True)
        user("demo_buyer", "buyer", "Demo Buyer", organization="Demo Wholesale Ltd.")
        agent = user("demo_agent", "agent", "Demo Field Agent")
        AgentProfile.objects.get_or_create(
            user=agent, defaults={"region": "Bogura", "approval_status": "approved", "review_note": "Demo account"}
        )
        pending = user("demo_agent_pending", "agent", "Demo Pending Agent")
        AgentProfile.objects.get_or_create(user=pending, defaults={"region": "Rajshahi"})

        created = 0
        for index, (crop, region, kg, price, grade, age, lat, lon) in enumerate(DEMO_BATCHES):
            client_uuid = uuid.uuid5(uuid.NAMESPACE_DNS, f"agritech-demo-batch-{index}")
            if CropBatch.objects.filter(agent=agent, client_uuid=client_uuid).exists():
                continue
            batch = CropBatch.objects.create(
                agent=agent, client_uuid=client_uuid, crop_name=crop, region=region,
                quantity_kg=kg, price_per_kg=price, latitude=lat, longitude=lon,
                harvest_date=timezone.localdate() - timedelta(days=age),
                notes="[DEMO DATA] Seeded by seed_demo; not a real harvest.",
            )
            photo = CropPhoto(batch=batch, client_uuid=uuid.uuid4())
            photo._image_format = "JPEG"
            photo.image = placeholder_photo(crop)
            photo.save()
            set_manual_grade(batch, grade, "[DEMO DATA] manual grade, not an AI prediction", admin)
            publish_batch(batch, actor=admin)
            created += 1

        self.stdout.write(self.style.SUCCESS(
            f"Demo data ready ({created} new listings).\n"
            f"  admin : demo_admin / {password}\n"
            f"  buyer : demo_buyer / {password}\n"
            f"  agent : demo_agent / {password}   (approved)\n"
            f"  agent : demo_agent_pending / {password}   (waiting for approval)"
        ))
