import json
from flask          import Blueprint, render_template, request, session, redirect, url_for, flash, abort
from models         import Organization, Announcement, PageView, OrgMembership, Event
from extensions     import db
from sqlalchemy     import desc, or_
from datetime       import datetime, timedelta, timezone

home_bp = Blueprint("home", __name__)

@home_bp.route("/landing")
def landing():
    if session.get("user_id"):
        return redirect(url_for("home.index"))
    return render_template("landing.html")

@home_bp.route("/")
def index():
    if not session.get("user_id"):
        return redirect(url_for("home.landing"))

    manila_tz = timezone(timedelta(hours=8))
    now = datetime.now(manila_tz).replace(tzinfo=None)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = now.replace(hour=23, minute=59, second=59, microsecond=999999)

    search_query = request.args.get("search", "").strip()
    category_filter = request.args.get("category", "").strip()

    orgs_query = Organization.query.filter(Organization.status == Organization.STATUS_APPROVED)
    announcements_query = Announcement.query.join(Organization).filter(
        Organization.status == Organization.STATUS_APPROVED,
        Announcement.status == Announcement.STATUS_APPROVED,
    )

    if search_query:
        orgs_query = orgs_query.filter(Organization.name.ilike(f"%{search_query}%"))
        announcements_query = announcements_query.filter(
            or_(
                Announcement.title.ilike(f"%{search_query}%"),
                Announcement.content.ilike(f"%{search_query}%"),
                Organization.name.ilike(f"%{search_query}%"),
            )
        )

    if category_filter and category_filter in Organization.VALID_CATEGORIES:
        orgs_query = orgs_query.filter(Organization.category == category_filter)
        announcements_query = announcements_query.filter(Organization.category == category_filter)

    recent_announcements = announcements_query.order_by(desc(Announcement.created_at)).limit(10).all()
    filtered_orgs = orgs_query.all()

    categorized_orgs = {
        "curricular": [],
        "extra-curricular": [],
        "department": []
    }
    for org in filtered_orgs:
        if org.category in categorized_orgs:
            categorized_orgs[org.category].append(org)

    events_query = Event.query.join(Organization).filter(
        Organization.status == Organization.STATUS_APPROVED
    )
    if search_query:
        events_query = events_query.filter(
            or_(
                Event.title.ilike(f"%{search_query}%"),
                Event.description.ilike(f"%{search_query}%"),
                Event.location.ilike(f"%{search_query}%"),
                Organization.name.ilike(f"%{search_query}%"),
            )
        )
    if category_filter and category_filter in Organization.VALID_CATEGORIES:
        events_query = events_query.filter(Organization.category == category_filter)

    all_events = events_query.order_by(Event.start_datetime.asc()).all()
    today_events = [
        e for e in all_events 
        if e.start_datetime <= today_end and e.end_datetime >= today_start
    ]

    category_colors = {
        "curricular": "#003366",
        "extra-curricular": "#e67e22",
        "department": "#28a745",
    }
    calendar_events = [
        {
            "id": e.id,
            "title": e.title,
            "start": e.start_datetime.isoformat(),
            "end": e.end_datetime.isoformat(),
            "color": category_colors.get(e.organization.category, "#003366"),
            "extendedProps": {
                "orgName": e.organization.name,
                "orgSlug": e.organization.slug,
                "location": e.location or "TBA",
                "description": e.description or "No description provided.",
                "timeRange": f"{e.start_datetime.strftime('%b %d, %Y %I:%M %p')} – {e.end_datetime.strftime('%b %d, %Y %I:%M %p')}",
                "deletionRequested": e.deletion_requested,
            },
        }
        for e in all_events
    ]

    return render_template(
        "home.html",
        recent_announcements=recent_announcements,
        categorized_orgs=categorized_orgs,
        today_events=today_events,
        now=now,
        calendar_events=calendar_events,
        search_query=search_query,
        category_filter=category_filter
    )

@home_bp.route("/org/<slug>")
def public_org_page(slug):
    org = Organization.query.filter_by(slug=slug).first_or_404()

    is_moderator = session.get("role") == "moderator"
    is_owner = session.get("role") == "org_admin" and session.get("user_id") == org.user_id
    if not org.is_approved and not (is_moderator or is_owner):
        abort(404)
    
    manila_tz = timezone(timedelta(hours=8))
    now = datetime.now(manila_tz).replace(tzinfo=None)

    sorted_events = sorted(org.events, key=lambda e: e.start_datetime)
    current_events = [e for e in sorted_events if e.start_datetime <= now <= e.end_datetime]
    upcoming_events = [e for e in sorted_events if e.start_datetime > now]


    org_links = []
    if org.links:
        try:
            org_links = json.loads(org.links)
        except:
            pass

    merch_search = request.args.get("merch_search", "").strip()

    if merch_search:
        filtered_products = [p for p in org.products if merch_search.lower() in p.name.lower() or (p.description and merch_search.lower() in p.description.lower())]
    else:
        filtered_products = org.products

    membership = None
    if session.get("user_id"):
        membership = OrgMembership.query.filter_by(
            user_id=session["user_id"],
            org_id=org.id
        ).first()

    if org.is_approved:
        try:
            new_view = PageView(org_id=org.id)
            db.session.add(new_view)
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            print(f"Failed to save PageView: {e}")

    approved_announcements = sorted(
        [a for a in org.announcements if a.is_approved],
        key=lambda x: x.created_at,
        reverse=True,
    )

    return render_template(
        "org_page.html",
        org=org,
        org_links=org_links,
        products=filtered_products,
        announcements=approved_announcements,
        merch_search=merch_search,
        membership=membership,
        current_events=current_events,
        upcoming_events=upcoming_events
    )

@home_bp.route("/org/<int:org_id>/join", methods=["POST"])
def join_org(org_id):
    if not session.get("user_id"):
        flash("Please log in to join an organization.")
        return redirect(url_for("auth.login"))

    org = Organization.query.get_or_404(org_id)
    if not org.is_approved:
        abort(404)

    if session.get("role") != "student":
        flash("Only student accounts can join organizations.")
        return redirect(url_for("home.public_org_page", slug=org.slug))

    if org.category != "extra-curricular":
        flash("You are automatically a member of your curricular and department organizations.")
        return redirect(url_for("home.public_org_page", slug=org.slug))

    existing = OrgMembership.query.filter_by(user_id=session["user_id"], org_id=org.id).first()
    if existing:
        if existing.status == "rejected":
            existing.status = "pending"
            db.session.commit()
            flash("Membership application re-submitted!")
        else:
            flash("You already have an active or pending membership.")
        return redirect(url_for("home.public_org_page", slug=org.slug))

    new_membership = OrgMembership(
        user_id=session["user_id"],
        org_id=org.id,
        status="pending"
    )
    db.session.add(new_membership)
    db.session.commit()
    flash(f"Application sent to {org.name}!")
    return redirect(url_for("home.public_org_page", slug=org.slug))
