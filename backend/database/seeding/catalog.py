"""Static reference data: regions, product catalog and name pools."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ProductSpec:
    """A catalog product."""

    name: str
    sub_category: str
    price: float


@dataclass(frozen=True)
class CategorySpec:
    """A product category and its business characteristics."""

    name: str
    sku_prefix: str
    description: str
    line_share: float  # share of order lines before trends and seasonality
    margin_low: float  # per-product gross margin is drawn from this range
    margin_high: float
    return_reasons: tuple[tuple[str, float], ...]
    products: tuple[ProductSpec, ...]


# (region name, cities as (city, state))
REGIONS: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    (
        "West",
        (
            ("Los Angeles", "California"),
            ("San Francisco", "California"),
            ("Seattle", "Washington"),
            ("Portland", "Oregon"),
            ("Denver", "Colorado"),
            ("Phoenix", "Arizona"),
        ),
    ),
    (
        "East",
        (
            ("New York City", "New York"),
            ("Philadelphia", "Pennsylvania"),
            ("Boston", "Massachusetts"),
            ("Newark", "New Jersey"),
            ("Baltimore", "Maryland"),
            ("Charlotte", "North Carolina"),
        ),
    ),
    (
        "Central",
        (
            ("Chicago", "Illinois"),
            ("Detroit", "Michigan"),
            ("Minneapolis", "Minnesota"),
            ("Columbus", "Ohio"),
            ("Indianapolis", "Indiana"),
            ("St. Louis", "Missouri"),
        ),
    ),
    (
        "South",
        (
            ("Houston", "Texas"),
            ("Dallas", "Texas"),
            ("Atlanta", "Georgia"),
            ("Miami", "Florida"),
            ("Nashville", "Tennessee"),
            ("New Orleans", "Louisiana"),
        ),
    ),
)

_ELECTRONICS_RETURNS = (
    ("Defective", 0.45),
    ("Not as Described", 0.20),
    ("Changed Mind", 0.20),
    ("Damaged in Transit", 0.10),
    ("Wrong Item", 0.05),
)
_APPAREL_RETURNS = (
    ("Changed Mind", 0.45),
    ("Not as Described", 0.30),
    ("Wrong Item", 0.15),
    ("Defective", 0.05),
    ("Damaged in Transit", 0.05),
)
_GENERAL_RETURNS = (
    ("Changed Mind", 0.30),
    ("Defective", 0.25),
    ("Damaged in Transit", 0.20),
    ("Not as Described", 0.15),
    ("Wrong Item", 0.10),
)

CATEGORIES: tuple[CategorySpec, ...] = (
    CategorySpec(
        name="Electronics",
        sku_prefix="ELE",
        description="Phones, laptops, audio and displays",
        line_share=0.22,
        margin_low=0.16,
        margin_high=0.24,
        return_reasons=_ELECTRONICS_RETURNS,
        products=(
            ProductSpec("Nova X1 Smartphone", "Phones", 699.00),
            ProductSpec("Nova Lite Smartphone", "Phones", 349.00),
            ProductSpec("AeroBook 14 Laptop", "Laptops", 1149.00),
            ProductSpec("AeroBook Air 13 Laptop", "Laptops", 899.00),
            ProductSpec("PulseBuds Wireless Earbuds", "Audio", 129.00),
            ProductSpec("StudioMax Over-Ear Headphones", "Audio", 249.00),
            ProductSpec("Boom Mini Bluetooth Speaker", "Audio", 59.00),
            ProductSpec("ClearView 27in Monitor", "Displays", 279.00),
            ProductSpec("CinemaView 55in 4K TV", "Displays", 549.00),
            ProductSpec("USB-C Charging Hub", "Accessories", 45.00),
        ),
    ),
    CategorySpec(
        name="Furniture",
        sku_prefix="FUR",
        description="Chairs, desks, storage and living room furniture",
        line_share=0.16,
        margin_low=0.26,
        margin_high=0.34,
        return_reasons=_GENERAL_RETURNS,
        products=(
            ProductSpec("Ergo Task Chair", "Chairs", 249.00),
            ProductSpec("Executive Leather Chair", "Chairs", 429.00),
            ProductSpec("Oakline Bookcase", "Storage", 189.00),
            ProductSpec("Walnut Writing Desk", "Desks", 379.00),
            ProductSpec("Adjustable Standing Desk", "Desks", 599.00),
            ProductSpec("Lowline TV Stand", "Living Room", 219.00),
            ProductSpec("Metro Filing Cabinet", "Storage", 159.00),
            ProductSpec("Cozy Fabric Sofa", "Living Room", 849.00),
            ProductSpec("Round Coffee Table", "Living Room", 129.00),
            ProductSpec("Foldable Meeting Table", "Desks", 289.00),
        ),
    ),
    CategorySpec(
        name="Office Supplies",
        sku_prefix="OFF",
        description="Stationery, paper and desk essentials",
        line_share=0.24,
        margin_low=0.34,
        margin_high=0.42,
        return_reasons=_GENERAL_RETURNS,
        products=(
            ProductSpec("Gel Pen Pack (12)", "Writing", 9.99),
            ProductSpec("Premium Notebook Set (5)", "Paper", 18.50),
            ProductSpec("A4 Copy Paper Ream (500)", "Paper", 6.99),
            ProductSpec("Desk Organizer Tray", "Organization", 24.00),
            ProductSpec("Heavy-Duty Stapler", "Desk Tools", 14.50),
            ProductSpec("Sticky Notes Bulk Pack", "Paper", 11.25),
            ProductSpec("Laser Printer Toner", "Printing", 89.00),
            ProductSpec("Whiteboard Markers (8)", "Writing", 12.00),
            ProductSpec("Binder Clips Assorted", "Desk Tools", 4.75),
            ProductSpec("Wireless Presenter Remote", "Presentation", 39.00),
        ),
    ),
    CategorySpec(
        name="Clothing",
        sku_prefix="CLO",
        description="Apparel, footwear and accessories",
        line_share=0.16,
        margin_low=0.42,
        margin_high=0.55,
        return_reasons=_APPAREL_RETURNS,
        products=(
            ProductSpec("Classic Cotton T-Shirt", "Tops", 19.00),
            ProductSpec("Slim-Fit Denim Jeans", "Bottoms", 59.00),
            ProductSpec("Fleece Pullover Hoodie", "Tops", 49.00),
            ProductSpec("Waterproof Rain Jacket", "Outerwear", 89.00),
            ProductSpec("Wool Blend Winter Coat", "Outerwear", 159.00),
            ProductSpec("Everyday Running Sneakers", "Footwear", 79.00),
            ProductSpec("Leather Ankle Boots", "Footwear", 119.00),
            ProductSpec("Merino Wool Scarf", "Accessories", 34.00),
            ProductSpec("Performance Polo Shirt", "Tops", 39.00),
            ProductSpec("Stretch Chino Pants", "Bottoms", 54.00),
        ),
    ),
    CategorySpec(
        name="Home & Kitchen",
        sku_prefix="HOM",
        description="Appliances, cookware, bedding and lighting",
        line_share=0.12,
        margin_low=0.30,
        margin_high=0.38,
        return_reasons=_GENERAL_RETURNS,
        products=(
            ProductSpec("Programmable Air Fryer", "Appliances", 89.00),
            ProductSpec("Countertop Blender", "Appliances", 69.00),
            ProductSpec("Nonstick Cookware Set", "Cookware", 129.00),
            ProductSpec("Chef's Knife Set", "Cookware", 79.00),
            ProductSpec("Robot Vacuum Cleaner", "Appliances", 299.00),
            ProductSpec("Memory Foam Pillow", "Bedding", 34.00),
            ProductSpec("Egyptian Cotton Sheet Set", "Bedding", 79.00),
            ProductSpec("Smart LED Desk Lamp", "Lighting", 42.00),
            ProductSpec("Insulated Coffee Maker", "Appliances", 109.00),
            ProductSpec("Glass Food Storage Set", "Kitchen Storage", 26.00),
        ),
    ),
    CategorySpec(
        name="Sports & Outdoors",
        sku_prefix="SPO",
        description="Fitness, camping and cycling gear",
        line_share=0.10,
        margin_low=0.28,
        margin_high=0.36,
        return_reasons=_GENERAL_RETURNS,
        products=(
            ProductSpec("Yoga Mat Pro", "Fitness", 29.00),
            ProductSpec("Adjustable Dumbbell Pair", "Fitness", 149.00),
            ProductSpec("Trail Hiking Backpack", "Outdoor", 89.00),
            ProductSpec("Insulated Water Bottle", "Outdoor", 24.00),
            ProductSpec("Two-Person Camping Tent", "Outdoor", 179.00),
            ProductSpec("Road Cycling Helmet", "Cycling", 69.00),
            ProductSpec("Resistance Band Set", "Fitness", 19.00),
            ProductSpec("Trekking Poles Pair", "Outdoor", 49.00),
            ProductSpec("Fitness Smartwatch", "Wearables", 199.00),
            ProductSpec("Foam Roller", "Fitness", 22.00),
        ),
    ),
)

FIRST_NAMES: tuple[str, ...] = (
    "Olivia", "Liam", "Emma", "Noah", "Ava", "Ethan", "Sophia", "Mason", "Isabella", "Lucas",
    "Mia", "Logan", "Amelia", "James", "Harper", "Aiden", "Evelyn", "Elijah", "Priya", "Arjun",
    "Mei", "Wei", "Fatima", "Omar", "Sofia", "Diego", "Aisha", "Kenji", "Grace", "Daniel",
)  # fmt: skip

LAST_NAMES: tuple[str, ...] = (
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis", "Martinez",
    "Lopez", "Wilson", "Anderson", "Thomas", "Taylor", "Moore", "Jackson", "Martin", "Lee",
    "Thompson", "White", "Harris", "Clark", "Lewis", "Robinson", "Walker", "Young", "Patel",
    "Nguyen", "Kim", "Singh",
)  # fmt: skip
