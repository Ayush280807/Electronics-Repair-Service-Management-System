"""
scheduler.py - The decision-making algorithms of the repair shop.

1. can_change_status()    - status workflow check (finite state machine)
2. assign_technician()    - pick the best technician (least-workload rule)
3. estimate_completion()  - expected ready date, skipping Sundays
4. priority_queue()       - order waiting jobs with a heap (priority queue)

None of these functions use the database. They receive plain Python data,
so they can be tested on their own.
"""

import heapq
import math
from datetime import date, datetime, timedelta

from ersms import config


def can_change_status(current, new):
    """True if the workflow allows moving from 'current' to 'new'.
    Example: Received -> Diagnosing is allowed, Received -> Delivered is not."""
    if current not in config.STATUS_FLOW:
        raise ValueError(f"Unknown status: {current}")
    return new in config.STATUS_FLOW[current]


def assign_technician(device_type, technicians, workload):
    """Choose a technician for a new job.

    technicians : list of dicts with technician_id, name, skills, experience_years
    workload    : dict {technician_id: number of open jobs}

    Rule: among technicians who have the skill AND have fewer than
    MAX_JOBS_PER_TECHNICIAN open jobs, choose the one with the fewest open
    jobs. If two are equal, choose the more experienced one; if still equal,
    the lower id. Returns None when nobody is free.
    """
    best = None
    best_key = None
    for tech in technicians:
        skills = [s.strip() for s in tech["skills"].split(",")]
        if device_type not in skills:
            continue                                   # cannot repair this device
        jobs = workload.get(tech["technician_id"], 0)
        if jobs >= config.MAX_JOBS_PER_TECHNICIAN:
            continue                                   # already fully loaded
        key = (jobs, -tech["experience_years"], tech["technician_id"])
        if best_key is None or key < best_key:         # tuples compare item by item
            best, best_key = tech, key
    return best


def add_working_days(start, days):
    """Date that is 'days' working days after 'start' (Sunday is a holiday)."""
    current = start
    added = 0
    while added < days:
        current += timedelta(days=1)
        if current.weekday() != 6:                     # 6 means Sunday
            added += 1
    return current


def estimate_completion(received_date, device_type, priority):
    """Expected ready date. Urgent jobs take half the time (rounded up),
    low-priority jobs take one extra day."""
    if isinstance(received_date, str):
        received_date = datetime.strptime(received_date, config.DATE_FORMAT).date()
    days = config.BASE_REPAIR_DAYS[device_type]
    if priority == "Urgent":
        days = math.ceil(days / 2)
    elif priority == "Low":
        days += 1
    return add_working_days(received_date, days).strftime(config.DATE_FORMAT)


def queue_score(priority, received_date, today):
    """Higher score = should be repaired sooner.
    score = priority weight x 10 + days already waiting"""
    if isinstance(received_date, str):
        received_date = datetime.strptime(received_date, config.DATE_FORMAT).date()
    waiting = max((today - received_date).days, 0)
    return (config.PRIORITY_WEIGHT[priority] * config.PRIORITY_POINTS
            + waiting * config.WAIT_DAY_POINTS)


def priority_queue(jobs, today=None):
    """Return open jobs (not Ready/Delivered/Cancelled) in work order.

    heapq always pops the SMALLEST item, so we push the negative score:
    the job with the highest score comes out first. job_id breaks ties
    (older job first)."""
    today = today or date.today()
    heap = []
    for job in jobs:
        if job["status"] not in ("Received", "Diagnosing", "Repairing"):
            continue
        score = queue_score(job["priority"], job["received_date"], today)
        heapq.heappush(heap, (-score, job["job_id"], job))
    ordered = []
    while heap:
        neg_score, _, job = heapq.heappop(heap)
        ordered.append((-neg_score, job))
    return ordered
