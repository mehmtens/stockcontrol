"""US-09 screens: storage-location list and form (T-25)."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..auth import permission_required
from ..domain import LocationType, Permission
from ..services import StorageLocationService
from ..validation import RuleViolation, ValidationError
from . import service

bp = Blueprint("locations", __name__, url_prefix="/locations")
VIEW, MANAGE = Permission.VIEW_REFERENCE_DATA, Permission.MANAGE_REFERENCE_DATA
TYPES = [t.value for t in LocationType]


@bp.route("/")
@permission_required(VIEW)
def index():
    return render_template("locations/list.html", locations=service(StorageLocationService).all())


@bp.route("/new", methods=["GET", "POST"])
@permission_required(MANAGE)
def create():
    if request.method == "POST":
        try:
            location = service(StorageLocationService).create(request.form)
            flash(f"Location {location.location_code} saved.")
            return redirect(url_for(".index"))
        except ValidationError as error:
            return render_template("locations/form.html", values=request.form,
                                   errors=error.errors, location=None, types=TYPES), 400
    return render_template("locations/form.html", values={}, errors={}, location=None,
                           types=TYPES)


@bp.route("/<int:location_id>/edit", methods=["GET", "POST"])
@permission_required(MANAGE)
def edit(location_id):
    locations = service(StorageLocationService)
    location = locations.get(location_id)
    if request.method == "POST":
        try:
            locations.update(location_id, request.form)
            flash("Location updated.")
            return redirect(url_for(".index"))
        except ValidationError as error:
            return render_template("locations/form.html", values=request.form,
                                   errors=error.errors, location=location, types=TYPES), 400
    values = {"location_code": location.location_code, "name": location.name,
              "location_type": location.location_type.value, "capacity": str(location.capacity)}
    return render_template("locations/form.html", values=values, errors={}, location=location,
                           types=TYPES)


@bp.route("/<int:location_id>/delete", methods=["POST"])
@permission_required(MANAGE)
def delete(location_id):
    try:
        outcome = service(StorageLocationService).delete(location_id)
        flash("Location deleted." if outcome == "deleted" else
              "Location archived: past batches still refer to it.")
    except RuleViolation as error:
        flash(str(error), "error")
        return render_template("locations/list.html",
                               locations=service(StorageLocationService).all()), 409
    return redirect(url_for(".index"))
