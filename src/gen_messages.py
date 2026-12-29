"""Generate 500 labeled Keyhaven resident messages (synthetic, reproducible)."""
import json
import random
import uuid
from pathlib import Path

from faker import Faker

fake = Faker()
Faker.seed(42)
random.seed(42)

COMMUNITIES = ["Keyhaven Midtown", "Keyhaven Southend", "Keyhaven Uptown", "Keyhaven Lakeside"]
CHANNELS = ["sms", "email", "portal"]

# (category, urgency) -> templates. The last template in some lists is deliberately hard.
TEMPLATES = {
    ("maintenance", "emergency"): [
        "Water is pouring from my ceiling in the {room}, please send someone now!!",
        "No heat and it's {temp} degrees in here, I have a baby",
        "I smell gas near the stove in unit {unit}, what do I do",
        "Quick question about renewal, but first my toilet is overflowing and flooding the bathroom",
    ],
    ("maintenance", "normal"): [
        "My {appliance} stopped working, can someone take a look this week?",
        "The {room} light flickers when I turn it on",
        "Dripping faucet in the {room}, not urgent but it's annoying",
    ],
    ("rent_payment", "normal"): [
        "Can I pay rent on the {day} this month instead of the 1st?",
        "Portal won't take my card for rent, says error {code}",
        "Was I charged a late fee twice? I paid on the {day}",
    ],
    ("lease_renewal", "normal"): [
        "My lease ends in {months} months, what are the renewal options?",
        "Is the renewal rate negotiable? The increase seems high",
        "Can I switch to a {months}-month lease when I renew?",
    ],
    ("move_out", "normal"): [
        "I'm moving out on {date}, how do I give notice?",
        "When do I get my security deposit back after move-out?",
        "What condition does the unit need to be in for the move-out inspection?",
    ],
    ("noise_complaint", "high"): [
        "Neighbors in {unit} have been blasting music since {hour}pm and it's after midnight",
        "Dog upstairs barking all night again, third time this week",
        "Loud party next door, people in the hallway, can security come?",
    ],
    ("amenity", "low"): [
        "How do I book the clubhouse for a party on {date}?",
        "Is the pool open this weekend?",
        "The gym door code isn't working",
    ],
    ("leasing_inquiry", "normal"): [
        "Hi, do you have any {beds}-bedroom units available in {month}?",
        "What's the pet policy? I have a {pet}",
        "Can I schedule a tour of {community} this {weekday}?",
    ],
}


def slots() -> dict:
    """Random values for every placeholder. str.format ignores the ones a template doesn't use.

    Returns:
        A dict mapping each template placeholder (``room``, ``unit``, ``date``, ...) to a
        randomly chosen value, drawn from the seeded ``random`` and ``Faker`` generators.
    """
    return {
        "room": random.choice(["kitchen", "bathroom", "bedroom", "living room"]),
        "temp": random.randint(48, 58),
        "unit": f"{random.randint(1, 4)}{random.randint(0, 2)}{random.randint(1, 9)}",
        "appliance": random.choice(["dishwasher", "washer", "fridge", "microwave"]),
        "day": random.choice(["5th", "8th", "10th", "15th"]),
        "code": random.randint(400, 599),
        "months": random.choice([2, 3, 6, 12]),
        "date": fake.date_between(start_date="+5d", end_date="+60d").strftime("%b %d"),
        "hour": random.randint(9, 11),
        "beds": random.choice([1, 2, 3]),
        "month": fake.month_name(),
        "pet": random.choice(["cat", "small dog", "60 lb lab"]),
        "community": random.choice(COMMUNITIES),
        "weekday": fake.day_of_week(),
    }


def add_noise(text: str) -> str:
    """Real messages are messy: some lowercase, some typos.

    Args:
        text: A clean message body.

    Returns:
        The text, lowercased about 30% of the time and with the first "the " turned
        into "teh " about 15% of the time.
    """
    if random.random() < 0.3:
        text = text.lower()
    if random.random() < 0.15:
        text = text.replace("the ", "teh ", 1)
    return text


def main(n: int = 500) -> None:
    """Generate ``n`` labeled messages and write them to ``data/messages.jsonl``.

    Each line is one JSON object with a message id, resident, community, channel, the
    noisy body, and the true ``label_category`` / ``label_urgency`` for evaluation.

    Args:
        n: Number of messages to generate.
    """
    residents = [f"res_{i:04d}" for i in range(1, 121)]
    keys = list(TEMPLATES)
    rows = []
    for _ in range(n):
        category, urgency = random.choice(keys)
        text = random.choice(TEMPLATES[(category, urgency)]).format(**slots())
        rows.append({
            "message_id": str(uuid.UUID(int=random.getrandbits(128))),
            "resident_id": random.choice(residents),
            "community": random.choice(COMMUNITIES),
            "channel": random.choice(CHANNELS),
            "body": add_noise(text),
            "label_category": category,
            "label_urgency": urgency,
        })
    out = Path("data/messages.jsonl")
    out.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    print(f"Wrote {len(rows)} messages to {out}")


if __name__ == "__main__":
    main()