"""
Travel Agent Tools
==================
Rule-based tools that return realistic, structured data.
These simulate real API calls with deterministic outputs.

Tools:
- web_search: flights, general travel info
- places_search: hotels, restaurants, attractions
- weather_fetch: weather forecasts
- budget_tracker: running spend tally
- flight_search: detailed flight options
"""

import json
import random
from datetime import datetime, timedelta
from typing import Any
from rich.console import Console

console = Console()


# ─── Fake Data Banks ────────────────────────────────────────────────────────────

FLIGHT_DATA = {
    "tokyo": {
        "from_us": [
            {"airline": "Japan Airlines", "price": 850, "duration": "14h 30m", "stops": "direct", "departure": "10:00 AM", "arrival": "2:30 PM+1"},
            {"airline": "ANA", "price": 780, "duration": "13h 45m", "stops": "direct", "departure": "1:00 PM", "arrival": "4:45 PM+1"},
            {"airline": "United Airlines", "price": 650, "duration": "17h 20m", "stops": 1, "departure": "8:00 AM", "arrival": "1:20 AM+2"},
            {"airline": "Delta", "price": 720, "duration": "16h 10m", "stops": 1, "departure": "11:00 AM", "arrival": "3:10 AM+2"},
        ]
    },
    "kyoto": {
        "from_us": [
            {"airline": "Japan Airlines (via Tokyo)", "price": 870, "duration": "16h", "stops": 1, "departure": "10:00 AM", "arrival": "6:00 PM+1"},
            {"airline": "ANA (via Osaka)", "price": 800, "duration": "15h 30m", "stops": 1, "departure": "1:00 PM", "arrival": "8:30 PM+1"},
        ]
    },
    "rome": {
        "from_us": [
            {"airline": "Alitalia", "price": 680, "duration": "10h 15m", "stops": "direct", "departure": "9:00 PM", "arrival": "12:15 PM+1"},
            {"airline": "Delta", "price": 620, "duration": "12h 30m", "stops": 1, "departure": "6:00 PM", "arrival": "10:30 AM+1"},
            {"airline": "American Airlines", "price": 590, "duration": "13h 45m", "stops": 1, "departure": "4:00 PM", "arrival": "9:45 AM+1"},
        ]
    },
    "florence": {
        "from_us": [
            {"airline": "Lufthansa (via Munich)", "price": 710, "duration": "13h", "stops": 1, "departure": "5:00 PM", "arrival": "10:00 AM+1"},
            {"airline": "Swiss Air (via Zurich)", "price": 740, "duration": "12h 45m", "stops": 1, "departure": "7:00 PM", "arrival": "11:45 AM+1"},
        ]
    },
    "bali": {
        "from_us": [
            {"airline": "Singapore Airlines", "price": 950, "duration": "22h", "stops": 1, "departure": "11:00 PM", "arrival": "9:00 PM+1"},
            {"airline": "Cathay Pacific", "price": 880, "duration": "24h", "stops": 1, "departure": "2:00 PM", "arrival": "6:00 PM+1"},
        ]
    },
    "paris": {
        "from_us": [
            {"airline": "Air France", "price": 580, "duration": "8h 30m", "stops": "direct", "departure": "6:00 PM", "arrival": "8:30 AM+1"},
            {"airline": "Delta", "price": 540, "duration": "10h", "stops": 1, "departure": "4:00 PM", "arrival": "8:00 AM+1"},
            {"airline": "United", "price": 510, "duration": "11h 15m", "stops": 1, "departure": "3:00 PM", "arrival": "8:15 AM+1"},
        ]
    },
    "amsterdam": {
        "from_us": [
            {"airline": "KLM", "price": 560, "duration": "8h 45m", "stops": "direct", "departure": "7:00 PM", "arrival": "9:45 AM+1"},
            {"airline": "Delta", "price": 520, "duration": "10h 30m", "stops": 1, "departure": "5:00 PM", "arrival": "9:30 AM+1"},
        ]
    },
    "switzerland": {
        "from_us": [
            {"airline": "Swiss Air", "price": 720, "duration": "10h", "stops": "direct", "departure": "8:00 PM", "arrival": "10:00 AM+1"},
            {"airline": "Lufthansa", "price": 680, "duration": "11h 30m", "stops": 1, "departure": "6:00 PM", "arrival": "9:30 AM+1"},
        ]
    },
    "default": {
        "from_us": [
            {"airline": "International Airlines", "price": 750, "duration": "12h", "stops": 1, "departure": "8:00 PM", "arrival": "10:00 AM+1"},
            {"airline": "Global Airways", "price": 680, "duration": "14h", "stops": 1, "departure": "6:00 PM", "arrival": "10:00 AM+1"},
        ]
    }
}

HOTEL_DATA = {
    "tokyo": [
        {"name": "Park Hyatt Tokyo", "price_per_night": 380, "rating": 4.8, "location": "Shinjuku", "amenities": ["spa", "pool", "concierge", "gym"], "description": "Iconic luxury hotel featured in Lost in Translation"},
        {"name": "Shinjuku Granbell Hotel", "price_per_night": 180, "rating": 4.5, "location": "Shinjuku", "amenities": ["rooftop bar", "gym", "restaurant"], "description": "Stylish boutique hotel in the heart of Shinjuku"},
        {"name": "Asakusa Culture Tourist Hotel", "price_per_night": 95, "rating": 4.2, "location": "Asakusa", "amenities": ["traditional decor", "near Senso-ji"], "description": "Budget-friendly option near historic Asakusa temple"},
        {"name": "Oakwood Apartments Azabu", "price_per_night": 220, "rating": 4.6, "location": "Azabu", "amenities": ["kitchen", "laundry", "gym"], "description": "Spacious serviced apartments great for longer stays"},
    ],
    "kyoto": [
        {"name": "The Ritz-Carlton Kyoto", "price_per_night": 520, "rating": 4.9, "location": "Kamogawa River", "amenities": ["spa", "pool", "traditional garden"], "description": "Luxury riverside hotel blending modern and traditional"},
        {"name": "Mitsui Garden Hotel Kyoto", "price_per_night": 160, "rating": 4.4, "location": "Downtown", "amenities": ["onsen", "restaurant", "concierge"], "description": "Mid-range hotel with authentic Japanese onsen"},
        {"name": "Piece Hostel Sanjo", "price_per_night": 45, "rating": 4.3, "location": "Sanjo", "amenities": ["shared kitchen", "bike rental", "lounge"], "description": "Highly rated budget hostel popular with travelers"},
    ],
    "rome": [
        {"name": "Hotel Hassler Roma", "price_per_night": 650, "rating": 4.9, "location": "Spanish Steps", "amenities": ["rooftop restaurant", "spa", "concierge"], "description": "Historic luxury at the top of the Spanish Steps"},
        {"name": "Hotel Artemide", "price_per_night": 195, "rating": 4.6, "location": "Via Nazionale", "amenities": ["spa", "bar", "free WiFi"], "description": "Elegant 4-star near Termini station"},
        {"name": "The Yellow Roma Hostel", "price_per_night": 35, "rating": 4.1, "location": "Near Termini", "amenities": ["bar", "kitchen", "social events"], "description": "Famous party hostel great for solo travelers"},
        {"name": "Residenza Napoleone III", "price_per_night": 280, "rating": 4.7, "location": "Piazza Navona area", "amenities": ["frescoed ceilings", "butler service"], "description": "Boutique hotel in a historic palace"},
    ],
    "florence": [
        {"name": "Portrait Firenze", "price_per_night": 580, "rating": 4.9, "location": "Ponte Vecchio", "amenities": ["rooftop terrace", "butler", "spa"], "description": "Salvatore Ferragamo luxury hotel overlooking Arno River"},
        {"name": "Hotel Davanzati", "price_per_night": 165, "rating": 4.6, "location": "City Center", "amenities": ["free wine hour", "concierge", "safe"], "description": "Charming family-run hotel near Piazza della Signoria"},
        {"name": "Plus Florence Hostel", "price_per_night": 30, "rating": 4.0, "location": "Santa Maria Novella", "amenities": ["pool", "gym", "bar"], "description": "Budget option with surprisingly good amenities"},
    ],
    "amalfi coast": [
        {"name": "Belmond Hotel Caruso", "price_per_night": 950, "rating": 5.0, "location": "Ravello", "amenities": ["infinity pool", "spa", "michelin dining"], "description": "One of the world's most spectacular hotels"},
        {"name": "Hotel Luna Convento", "price_per_night": 280, "rating": 4.6, "location": "Amalfi town", "amenities": ["cliffside pool", "restaurant", "boat trips"], "description": "Former monastery turned stunning coastal hotel"},
        {"name": "Hostel Brikette", "price_per_night": 45, "rating": 4.2, "location": "Positano hills", "amenities": ["pool", "terrace", "kitchen"], "description": "Best budget option on the Amalfi Coast"},
    ],
    "bali": [
        {"name": "Four Seasons Bali at Sayan", "price_per_night": 780, "rating": 4.9, "location": "Ubud", "amenities": ["infinity pool", "spa", "yoga", "jungle views"], "description": "Iconic resort suspended above the Ayung River"},
        {"name": "Komaneka at Bisma", "price_per_night": 320, "rating": 4.8, "location": "Ubud", "amenities": ["pool villa", "spa", "rice terrace views"], "description": "Boutique resort with stunning valley views"},
        {"name": "Seminyak Beach Resort", "price_per_night": 150, "rating": 4.3, "location": "Seminyak", "amenities": ["beach access", "pool", "surf school"], "description": "Popular beach resort great for surfers"},
    ],
    "paris": [
        {"name": "Hotel Le Meurice", "price_per_night": 890, "rating": 4.9, "location": "Tuileries", "amenities": ["michelin restaurant", "spa", "butler"], "description": "Palace hotel called the hotel of kings"},
        {"name": "Hotel des Grands Boulevards", "price_per_night": 220, "rating": 4.7, "location": "2nd Arrondissement", "amenities": ["rooftop bar", "bistro", "garden"], "description": "Chic boutique hotel in historic passage"},
        {"name": "Generator Paris Hostel", "price_per_night": 40, "rating": 4.2, "location": "10th Arrondissement", "amenities": ["bar", "cafe", "social events"], "description": "Trendy hostel near Canal Saint-Martin"},
        {"name": "Hotel Eiffel Trocadero", "price_per_night": 185, "rating": 4.5, "location": "16th near Eiffel Tower", "amenities": ["breakfast included", "concierge"], "description": "Well-located mid-range near Eiffel Tower"},
    ],
    "amsterdam": [
        {"name": "Hotel V Nesplein", "price_per_night": 195, "rating": 4.6, "location": "City Center", "amenities": ["bar", "bike rental", "lounge"], "description": "Hip boutique hotel in a former bank"},
        {"name": "The Student Hotel Amsterdam", "price_per_night": 85, "rating": 4.3, "location": "Westerpark", "amenities": ["pool", "gym", "coworking"], "description": "Modern hybrid hotel popular with young travelers"},
        {"name": "Pulitzer Amsterdam", "price_per_night": 350, "rating": 4.8, "location": "Canal Ring", "amenities": ["canal views", "garden", "bar"], "description": "25 interconnected canal houses turned luxury hotel"},
    ],
    "switzerland": [
        {"name": "Badrutt's Palace Hotel", "price_per_night": 980, "rating": 4.9, "location": "St. Moritz", "amenities": ["ski-in/ski-out", "spa", "multiple restaurants"], "description": "Legendary alpine palace hotel"},
        {"name": "Hotel Belvedere Grindelwald", "price_per_night": 280, "rating": 4.7, "location": "Grindelwald", "amenities": ["mountain views", "spa", "ski access"], "description": "Classic Swiss hotel with Eiger views"},
        {"name": "Youth Hostel Interlaken", "price_per_night": 55, "rating": 4.4, "location": "Interlaken", "amenities": ["mountain views", "kitchen", "activities"], "description": "Best budget base for Swiss adventures"},
        {"name": "Victoria-Jungfrau Grand Hotel", "price_per_night": 450, "rating": 4.8, "location": "Interlaken", "amenities": ["spa", "pool", "multiple restaurants", "mountain views"], "description": "Historic grand hotel in heart of Interlaken"},
    ],
    "default": [
        {"name": "Grand Central Hotel", "price_per_night": 180, "rating": 4.4, "location": "City Center", "amenities": ["pool", "gym", "restaurant"], "description": "Reliable mid-range city center hotel"},
        {"name": "Budget Inn Express", "price_per_night": 75, "rating": 3.9, "location": "Near Airport", "amenities": ["free parking", "breakfast"], "description": "No-frills but clean and well-located"},
        {"name": "Boutique Stays", "price_per_night": 245, "rating": 4.7, "location": "Downtown", "amenities": ["rooftop bar", "concierge", "spa"], "description": "Trendy boutique option in the heart of downtown"},
    ]
}

RESTAURANT_DATA = {
    "tokyo": [
        {"name": "Sukiyabashi Jiro", "cuisine": "Sushi", "price_range": "$$$$$", "rating": 4.9, "dietary": [], "location": "Ginza", "note": "World famous 3-Michelin-star sushi - HEAVY SEAFOOD/SHELLFISH"},
        {"name": "Narisawa", "cuisine": "Innovative Japanese", "price_range": "$$$$", "rating": 4.8, "dietary": ["can_accommodate"], "location": "Minami-Aoyama", "note": "Creative tasting menus, can accommodate dietary restrictions"},
        {"name": "Ichiran Ramen", "cuisine": "Ramen", "price_range": "$$", "rating": 4.6, "dietary": ["pork-free options"], "location": "Multiple", "note": "Solo dining ramen booths, very safe for dietary needs"},
        {"name": "Gonpachi Nishi-Azabu", "cuisine": "Izakaya", "price_range": "$$$", "rating": 4.5, "dietary": ["vegetarian options"], "location": "Nishi-Azabu", "note": "Inspiration for Kill Bill restaurant scene"},
        {"name": "Tsukiji Outer Market Stalls", "cuisine": "Seafood/Street Food", "price_range": "$", "rating": 4.7, "dietary": [], "location": "Tsukiji", "note": "WARNING: HEAVY SHELLFISH - raw seafood market stalls"},
    ],
    "kyoto": [
        {"name": "Kikunoi Honten", "cuisine": "Kaiseki", "price_range": "$$$$", "rating": 4.9, "dietary": ["can_accommodate"], "location": "Higashiyama", "note": "Traditional multi-course kaiseki, notify of restrictions"},
        {"name": "Nishiki Market Street Food", "cuisine": "Street Food", "price_range": "$", "rating": 4.5, "dietary": [], "location": "Downtown", "note": "Various stalls - check individual items for shellfish"},
        {"name": "Menbakaichidai", "cuisine": "Ramen", "price_range": "$$", "rating": 4.4, "dietary": [], "location": "Downtown", "note": "Famous fire ramen restaurant"},
    ],
    "rome": [
        {"name": "La Pergola", "cuisine": "Italian Fine Dining", "price_range": "$$$$$", "rating": 4.9, "dietary": ["accommodating"], "location": "Cavalieri Hotel", "note": "Romes only 3-Michelin-star restaurant"},
        {"name": "Tonnarello", "cuisine": "Roman Trattoria", "price_range": "$$", "rating": 4.6, "dietary": ["vegetarian options"], "location": "Trastevere", "note": "Classic Roman pasta, beloved by locals"},
        {"name": "Supplì Roma", "cuisine": "Street Food", "price_range": "$", "rating": 4.5, "dietary": ["vegetarian options"], "location": "Trastevere", "note": "Best supplì rice balls in Rome"},
        {"name": "Roscioli", "cuisine": "Deli and Restaurant", "price_range": "$$$", "rating": 4.8, "dietary": ["accommodating"], "location": "Campo de Fiori", "note": "Legendary deli with outstanding wine cellar"},
    ],
    "amalfi": [
        {"name": "Il Faro di Capo d'Orso", "cuisine": "Seafood", "price_range": "$$$$", "rating": 4.8, "dietary": [], "location": "Maiori", "note": "HEAVY SEAFOOD - spectacular views but shellfish everywhere"},
        {"name": "Da Gemma", "cuisine": "Traditional Amalfitan", "price_range": "$$$", "rating": 4.7, "dietary": ["can_accommodate"], "location": "Amalfi town", "note": "Historic restaurant since 1872, can accommodate restrictions"},
        {"name": "Il Pirata di Positano", "cuisine": "Seafood/Pizza", "price_range": "$$", "rating": 4.5, "dietary": ["pizza options"], "location": "Positano beach", "note": "Casual beachfront dining"},
    ],
    "paris": [
        {"name": "Guy Savoy", "cuisine": "French Fine Dining", "price_range": "$$$$$", "rating": 4.9, "dietary": ["accommodating"], "location": "1st Arr.", "note": "3-Michelin-star temple of French cuisine"},
        {"name": "Le Comptoir du Relais", "cuisine": "French Bistro", "price_range": "$$$", "rating": 4.7, "dietary": ["some options"], "location": "Saint-Germain", "note": "Perfect Parisian bistro experience"},
        {"name": "Breizh Café", "cuisine": "Crêperie", "price_range": "$$", "rating": 4.6, "dietary": ["gluten-free options", "vegetarian"], "location": "Marais", "note": "Best galettes and crêpes in Paris"},
        {"name": "Septime", "cuisine": "Modern French", "price_range": "$$$$", "rating": 4.8, "dietary": ["accommodating"], "location": "11th Arr.", "note": "Trendy natural wine bistro, book months ahead"},
    ],
    "amsterdam": [
        {"name": "Ciel Bleu", "cuisine": "French Fine Dining", "price_range": "$$$$$", "rating": 4.8, "dietary": ["accommodating"], "location": "Okura Hotel", "note": "2-Michelin-star with canal panorama"},
        {"name": "Rijks Restaurant", "cuisine": "Modern Dutch", "price_range": "$$$$", "rating": 4.7, "dietary": ["accommodating"], "location": "Rijksmuseum", "note": "Inside the Rijksmuseum, innovative Dutch cuisine"},
        {"name": "Brouwerij 't IJ", "cuisine": "Brewery/Pub Food", "price_range": "$$", "rating": 4.5, "dietary": ["vegetarian options"], "location": "Windmill", "note": "Craft beer brewery in a real windmill"},
        {"name": "FEBO", "cuisine": "Dutch Fast Food", "price_range": "$", "rating": 4.0, "dietary": [], "location": "Multiple", "note": "Iconic vending machine fast food, Dutch experience"},
    ],
    "default": [
        {"name": "Local Favorites Restaurant", "cuisine": "Local", "price_range": "$$", "rating": 4.4, "dietary": ["accommodating"], "location": "City Center", "note": "Well-regarded local spot"},
        {"name": "International Bistro", "cuisine": "International", "price_range": "$$$", "rating": 4.5, "dietary": ["accommodating"], "location": "Downtown", "note": "Reliable international menu"},
    ]
}

WEATHER_DATA = {
    "tokyo": {"season": "spring", "conditions": ["partly cloudy", "sunny", "mild rain"], "temp_range": (62, 75), "notes": "Cherry blossom season April. Rainy season June-July."},
    "kyoto": {"season": "spring", "conditions": ["sunny", "partly cloudy"], "temp_range": (60, 73), "notes": "Beautiful temple gardens year-round."},
    "rome": {"season": "summer", "conditions": ["sunny", "hot", "clear"], "temp_range": (75, 92), "notes": "Very hot in July-August. Best spring/fall."},
    "florence": {"season": "summer", "conditions": ["sunny", "hot"], "temp_range": (73, 90), "notes": "Hot summers, mild winters."},
    "amalfi coast": {"season": "summer", "conditions": ["sunny", "warm", "breezy"], "temp_range": (72, 86), "notes": "Perfect summer destination. Crowded July-August."},
    "bali": {"season": "dry", "conditions": ["sunny", "humid", "tropical"], "temp_range": (75, 88), "notes": "Dry season May-September. Wet season Oct-April."},
    "paris": {"season": "spring", "conditions": ["partly cloudy", "mild", "occasional rain"], "temp_range": (55, 70), "notes": "Spring and fall are best. Summers crowded."},
    "amsterdam": {"season": "spring", "conditions": ["cloudy", "mild", "rain"], "temp_range": (50, 65), "notes": "Bring umbrella always. Tulip season April."},
    "switzerland": {"season": "winter", "conditions": ["snowy", "cold", "clear alpine"], "temp_range": (20, 40), "notes": "Ski season Dec-March. Summer hiking great too."},
    "default": {"season": "mild", "conditions": ["partly cloudy", "mild"], "temp_range": (60, 75), "notes": "Pack layers for variable weather."}
}

ACTIVITIES_DATA = {
    "tokyo": [
        {"name": "TeamLab Borderless Digital Art", "type": "museum", "duration": "3-4 hours", "price": 32, "booking": "required", "notes": "Immersive digital art experience"},
        {"name": "Senso-ji Temple Morning Visit", "type": "cultural", "duration": "2 hours", "price": 0, "booking": "not required", "notes": "Go early to avoid crowds"},
        {"name": "Tsukiji Fish Market Tour", "type": "food_tour", "duration": "3 hours", "price": 25, "booking": "recommended", "notes": "WARNING: shellfish heavy environment"},
        {"name": "Shibuya Crossing & Harajuku", "type": "sightseeing", "duration": "4 hours", "price": 0, "booking": "not required", "notes": "Best at night for crossing"},
        {"name": "Day Trip to Mount Fuji", "type": "nature", "duration": "full day", "price": 80, "booking": "required", "notes": "Weather dependent"},
        {"name": "Sumo Morning Practice Visit", "type": "cultural", "duration": "2 hours", "price": 15, "booking": "required", "notes": "Early morning, very authentic"},
    ],
    "kyoto": [
        {"name": "Arashiyama Bamboo Grove", "type": "nature", "duration": "2-3 hours", "price": 0, "booking": "not required", "notes": "Go at sunrise to avoid crowds"},
        {"name": "Fushimi Inari Shrine Hike", "type": "cultural/nature", "duration": "3-4 hours", "price": 0, "booking": "not required", "notes": "Thousands of torii gates, stunning"},
        {"name": "Nishiki Market Food Walk", "type": "food_tour", "duration": "2 hours", "price": 20, "booking": "recommended", "notes": "Check stalls for shellfish"},
        {"name": "Traditional Tea Ceremony", "type": "cultural", "duration": "1.5 hours", "price": 45, "booking": "required", "notes": "Authentic cultural experience"},
        {"name": "Geisha District (Gion) Evening Walk", "type": "cultural", "duration": "2 hours", "price": 0, "booking": "not required", "notes": "Best chance to spot geiko/maiko"},
    ],
    "rome": [
        {"name": "Colosseum Skip-the-Line Tour", "type": "historical", "duration": "3 hours", "price": 45, "booking": "required", "notes": "Book 2+ weeks ahead"},
        {"name": "Vatican Museums & Sistine Chapel", "type": "museum", "duration": "4-5 hours", "price": 35, "booking": "required", "notes": "Enormous queues without booking"},
        {"name": "Roman Forum Walking Tour", "type": "historical", "duration": "2 hours", "price": 25, "booking": "recommended", "notes": "Included with Colosseum ticket"},
        {"name": "Cooking Class - Roman Pasta", "type": "food", "duration": "3 hours", "price": 85, "booking": "required", "notes": "Make carbonara and cacio e pepe"},
        {"name": "Trastevere Evening Food Walk", "type": "food_tour", "duration": "3 hours", "price": 65, "booking": "recommended", "notes": "Best neighborhood for authentic Rome"},
    ],
    "paris": [
        {"name": "Eiffel Tower Summit", "type": "landmark", "duration": "2-3 hours", "price": 28, "booking": "required", "notes": "Book at least 2 weeks ahead"},
        {"name": "Louvre Museum", "type": "museum", "duration": "4-6 hours", "price": 22, "booking": "recommended", "notes": "Massive - plan what to see in advance"},
        {"name": "Montmartre & Sacre-Coeur Walk", "type": "sightseeing", "duration": "3 hours", "price": 0, "booking": "not required", "notes": "Best artists quarter in Paris"},
        {"name": "Seine River Cruise", "type": "sightseeing", "duration": "1 hour", "price": 18, "booking": "recommended", "notes": "Beautiful at sunset"},
        {"name": "Versailles Day Trip", "type": "historical", "duration": "full day", "price": 55, "booking": "required", "notes": "45 min from Paris by train"},
    ],
    "switzerland": [
        {"name": "Jungfraujoch - Top of Europe", "type": "nature", "duration": "full day", "price": 220, "booking": "required", "notes": "Highest railway station in Europe"},
        {"name": "Interlaken Paragliding", "type": "adventure", "duration": "3 hours", "price": 180, "booking": "required", "notes": "Spectacular alpine scenery"},
        {"name": "Lucerne Old Town & Chapel Bridge", "type": "sightseeing", "duration": "half day", "price": 0, "booking": "not required", "notes": "Most photographed bridge in Switzerland"},
        {"name": "Swiss Chocolate & Cheese Workshop", "type": "food", "duration": "2 hours", "price": 65, "booking": "required", "notes": "Learn to make fondue and chocolate"},
        {"name": "Skiing in Zermatt", "type": "adventure", "duration": "full day", "price": 95, "booking": "recommended", "notes": "Ski with Matterhorn views"},
    ],
    "default": [
        {"name": "City Walking Tour", "type": "sightseeing", "duration": "3 hours", "price": 25, "booking": "recommended", "notes": "Best way to get oriented"},
        {"name": "Local Food Tour", "type": "food", "duration": "3 hours", "price": 65, "booking": "required", "notes": "Sample local specialties"},
        {"name": "Museum Day Pass", "type": "museum", "duration": "full day", "price": 30, "booking": "recommended", "notes": "Access to main city museums"},
    ]
}


# ─── Budget Tracker State ────────────────────────────────────────────────────────

class BudgetTrackerState:
    """Simple in-memory budget tracker."""

    def __init__(self):
        self.total_budget: float = 0
        self.entries: list[dict] = []

    def reset(self, total: float):
        self.total_budget = total
        self.entries = []

    @property
    def spent(self):
        return sum(e["amount"] for e in self.entries)

    @property
    def remaining(self):
        return self.total_budget - self.spent

    def add(self, category: str, amount: float, description: str):
        self.entries.append({"category": category, "amount": amount, "description": description})


# Global budget state
_budget_state = BudgetTrackerState()


# ─── Tool Functions ──────────────────────────────────────────────────────────────

def web_search(query: str, location: str = "") -> dict:
    """
    Simulates web search for travel information.
    Returns realistic results based on query keywords.
    """
    console.print(f"  [dim]🔍 web_search: '{query}'[/dim]")
    query_lower = query.lower()

    # Detect flight queries
    if any(word in query_lower for word in ["flight", "fly", "airline", "airfare"]):
        dest = _extract_destination(query_lower)
        flights = FLIGHT_DATA.get(dest, FLIGHT_DATA["default"])["from_us"]
        return {
            "query": query,
            "results": [
                {
                    "title": f"{f['airline']} - {query}",
                    "snippet": f"Flight from ${f['price']}. Departs {f['departure']}, arrives {f['arrival']}. Duration: {f['duration']}. Stops: {f['stops']}",
                    "price": f"${f['price']}",
                    "url": f"https://flights.example.com/{dest}"
                }
                for f in flights
            ]
        }

    # General travel info
    dest = _extract_destination(query_lower) or location.lower()
    return {
        "query": query,
        "results": [
            {
                "title": f"Complete Travel Guide: {query.title()}",
                "snippet": f"Everything you need to know about {query}. Best time to visit, local tips, transportation options, and must-see attractions.",
                "url": "https://travel.example.com/guide"
            },
            {
                "title": f"Budget Tips for {location or 'Your Trip'}",
                "snippet": f"Save money on your trip with these insider tips. Average daily costs, free activities, and budget accommodation options.",
                "url": "https://budgettravel.example.com"
            },
            {
                "title": f"Safety & Entry Requirements",
                "snippet": f"Current visa requirements, safety ratings, and travel advisories for your destination.",
                "url": "https://travel.state.gov"
            }
        ]
    }


def places_search(query: str, location: str, place_type: str = "hotel") -> dict:
    """
    Search for hotels, restaurants, attractions.
    Returns realistic options based on location.
    """
    console.print(f"  [dim]📍 places_search: '{query}' in {location} (type: {place_type})[/dim]")
    location_lower = location.lower()

    if place_type in ["hotel", "accommodation", "hostel"]:
        places = HOTEL_DATA.get(location_lower, HOTEL_DATA["default"])
        return {
            "query": query,
            "location": location,
            "type": "hotels",
            "places": [
                {
                    "name": h["name"],
                    "price_per_night": h["price_per_night"],
                    "price": f"${h['price_per_night']}/night",
                    "rating": h["rating"],
                    "location": h["location"],
                    "amenities": h["amenities"],
                    "description": h["description"]
                }
                for h in places
            ]
        }

    elif place_type in ["restaurant", "food", "dining"]:
        restaurants = RESTAURANT_DATA.get(location_lower, RESTAURANT_DATA["default"])
        return {
            "query": query,
            "location": location,
            "type": "restaurants",
            "places": [
                {
                    "name": r["name"],
                    "cuisine": r["cuisine"],
                    "price_range": r["price_range"],
                    "rating": r["rating"],
                    "dietary": r.get("dietary", []),
                    "location": r["location"],
                    "note": r.get("note", ""),
                    "description": f"{r['cuisine']} restaurant, {r['price_range']} price range"
                }
                for r in restaurants
            ]
        }

    elif place_type in ["activity", "attraction", "things to do"]:
        activities = ACTIVITIES_DATA.get(location_lower, ACTIVITIES_DATA["default"])
        return {
            "query": query,
            "location": location,
            "type": "activities",
            "places": [
                {
                    "name": a["name"],
                    "type": a["type"],
                    "duration": a["duration"],
                    "price": f"${a['price']}" if a["price"] > 0 else "Free",
                    "price_value": a["price"],
                    "booking": a["booking"],
                    "description": a["notes"]
                }
                for a in activities
            ]
        }

    return {"query": query, "location": location, "places": [], "error": "Unknown place type"}


def weather_fetch(location: str, days: int = 5) -> dict:
    """Fetch weather forecast for a location."""
    console.print(f"  [dim]🌤 weather_fetch: {location} ({days} days)[/dim]")
    location_lower = location.lower()
    weather = WEATHER_DATA.get(location_lower, WEATHER_DATA["default"])

    base_date = datetime.now()
    forecast = []

    for i in range(min(days, 7)):
        date = base_date + timedelta(days=i)
        condition = random.choice(weather["conditions"])
        temp_low = random.randint(weather["temp_range"][0], weather["temp_range"][0] + 5)
        temp_high = random.randint(weather["temp_range"][1] - 5, weather["temp_range"][1])
        rain_chance = random.randint(10, 60) if "rain" in condition else random.randint(0, 20)

        forecast.append({
            "date": date.strftime("%A, %b %d"),
            "condition": condition.title(),
            "high": temp_high,
            "low": temp_low,
            "rain_chance": rain_chance,
            "humidity": random.randint(40, 80)
        })

    return {
        "city": location,
        "forecast": forecast,
        "season_notes": weather["notes"],
        "days_fetched": len(forecast)
    }


def budget_tracker(action: str, category: str = "", amount: float = 0,
                   description: str = "", total_budget: float = 0) -> dict:
    """
    Track trip spending.
    Actions: 'set_budget', 'add_expense', 'get_status'
    """
    console.print(f"  [dim]💰 budget_tracker: {action}[/dim]")

    if action == "set_budget":
        _budget_state.reset(total_budget)
        return {
            "status": "Budget set",
            "total_budget": total_budget,
            "spent": 0,
            "remaining": total_budget
        }

    elif action == "add_expense":
        _budget_state.add(category, amount, description)
        over = _budget_state.remaining < 0
        return {
            "status": "Expense recorded",
            "category": category,
            "amount": amount,
            "total_budget": _budget_state.total_budget,
            "spent": _budget_state.spent,
            "remaining": _budget_state.remaining,
            "over_budget": over,
            "warning": f"⚠️ OVER BUDGET by ${abs(_budget_state.remaining):.0f}!" if over else None,
            "entries": _budget_state.entries
        }

    elif action == "get_status":
        return {
            "total_budget": _budget_state.total_budget,
            "spent": _budget_state.spent,
            "remaining": _budget_state.remaining,
            "utilization_pct": (_budget_state.spent / _budget_state.total_budget * 100) if _budget_state.total_budget else 0,
            "entries": _budget_state.entries,
            "over_budget": _budget_state.remaining < 0
        }

    return {"error": f"Unknown action: {action}"}


def flight_search(origin: str, destination: str, date: str = "", passengers: int = 1) -> dict:
    """Detailed flight search between two cities."""
    console.print(f"  [dim]✈ flight_search: {origin} → {destination}[/dim]")
    dest_lower = destination.lower()
    flights = FLIGHT_DATA.get(dest_lower, FLIGHT_DATA["default"])["from_us"]

    return {
        "origin": origin,
        "destination": destination,
        "date": date or "Flexible",
        "passengers": passengers,
        "flights": [
            {
                **f,
                "total_price": f["price"] * passengers,
                "price_display": f"${f['price'] * passengers:,}"
            }
            for f in flights
        ],
        "currency": "USD"
    }


# ─── Tool Registry ───────────────────────────────────────────────────────────────

TOOL_REGISTRY = {
    "web_search": web_search,
    "places_search": places_search,
    "weather_fetch": weather_fetch,
    "budget_tracker": budget_tracker,
    "flight_search": flight_search,
}

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web for travel information, flights, general info about destinations",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query"},
                    "location": {"type": "string", "description": "Location context"}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "places_search",
            "description": "Search for hotels, restaurants, or activities in a location",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "What to search for"},
                    "location": {"type": "string", "description": "City or area"},
                    "place_type": {
                        "type": "string",
                        "enum": ["hotel", "restaurant", "activity"],
                        "description": "Type of place to search"
                    }
                },
                "required": ["query", "location", "place_type"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "weather_fetch",
            "description": "Get weather forecast for a destination",
            "parameters": {
                "type": "object",
                "properties": {
                    "location": {"type": "string", "description": "City name"},
                    "days": {"type": "integer", "description": "Number of days", "default": 5}
                },
                "required": ["location"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "budget_tracker",
            "description": "Track trip budget - set budget, add expenses, or check status",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["set_budget", "add_expense", "get_status"],
                        "description": "Action to perform"
                    },
                    "category": {"type": "string", "description": "Expense category"},
                    "amount": {"type": "number", "description": "Amount in USD"},
                    "description": {"type": "string", "description": "Description of expense"},
                    "total_budget": {"type": "number", "description": "Total budget when setting"}
                },
                "required": ["action"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "flight_search",
            "description": "Search for flights between two specific cities",
            "parameters": {
                "type": "object",
                "properties": {
                    "origin": {"type": "string", "description": "Departure city"},
                    "destination": {"type": "string", "description": "Arrival city"},
                    "date": {"type": "string", "description": "Travel date"},
                    "passengers": {"type": "integer", "description": "Number of passengers", "default": 1}
                },
                "required": ["origin", "destination"]
            }
        }
    }
]


# ─── Helper ──────────────────────────────────────────────────────────────────────

def _extract_destination(query: str) -> str:
    """Extract destination from query string."""
    destinations = list(FLIGHT_DATA.keys()) + list(HOTEL_DATA.keys())
    for dest in destinations:
        if dest in query:
            return dest
    return "default"


def execute_tool(tool_name: str, tool_args: dict) -> Any:
    """Execute a tool by name with given arguments."""
    if tool_name not in TOOL_REGISTRY:
        return {"error": f"Unknown tool: {tool_name}"}
    try:
        result = TOOL_REGISTRY[tool_name](**tool_args)
        return result
    except Exception as e:
        console.print(f"  [red]Tool error ({tool_name}): {e}[/red]")
        return {"error": str(e), "tool": tool_name}