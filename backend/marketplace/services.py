from django.db import transaction

from accounts.models import AgentProfile
from audit.services import record_event
from common.exceptions import ConflictError
from crops.models import CropBatch, Grade

from .models import Listing


def eligibility_problem(batch: CropBatch):
    """Return None when the batch may be listed, otherwise (code, message)."""
    if batch.is_listed:
        return "already_listed", "This batch is already on the marketplace."
    if batch.grade not in (Grade.A, Grade.B):
        if batch.grade == Grade.DISCARD:
            return "not_eligible", "Batches graded 'Discard' cannot be listed."
        return "not_eligible", "The batch must be graded A or B before it can be listed."
    if not batch.photos.exists():
        return "not_eligible", "The batch needs at least one photo."
    profile = AgentProfile.objects.filter(user_id=batch.agent_id).first()
    if profile is None or not profile.is_approved:
        return "not_eligible", "The batch's field agent is not approved."
    return None


@transaction.atomic
def publish_batch(batch: CropBatch, actor=None) -> Listing:
    batch = CropBatch.objects.select_for_update().get(pk=batch.pk)
    problem = eligibility_problem(batch)
    if problem:
        raise ConflictError(problem[1], code=problem[0])
    listing = Listing.objects.create(
        batch=batch, price_per_kg=batch.price_per_kg,
        available_quantity_kg=batch.quantity_kg, published_by=actor,
    )
    record_event(
        "listing.published", "listing", listing.id,
        {"batch_id": batch.id, "price_per_kg": listing.price_per_kg,
         "quantity_kg": listing.available_quantity_kg, "grade": batch.grade},
        actor=actor,
    )
    return listing


@transaction.atomic
def withdraw_listing(listing: Listing, actor=None) -> Listing:
    listing = Listing.objects.select_for_update().get(pk=listing.pk)
    if listing.status != Listing.Status.ACTIVE:
        raise ConflictError(f"Only active listings can be withdrawn (status: {listing.status}).", code="invalid_listing_state")
    listing.status = Listing.Status.WITHDRAWN
    listing.save(update_fields=["status", "updated_at"])
    record_event("listing.withdrawn", "listing", listing.id, {}, actor=actor)
    return listing
