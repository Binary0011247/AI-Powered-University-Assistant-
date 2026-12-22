"""Fixed catalogs used by the seeded generator."""

from datetime import date

DEPARTMENTS: tuple[dict[str, str], ...] = (
    {"code": "CSE", "name": "Computer Science", "name_hi": "कंप्यूटर विज्ञान"},
    {"code": "ECE", "name": "Electronics", "name_hi": "इलेक्ट्रॉनिक्स"},
    {"code": "ME", "name": "Mechanical Engineering", "name_hi": "यांत्रिक अभियांत्रिकी"},
    {"code": "CE", "name": "Civil Engineering", "name_hi": "सिविल अभियांत्रिकी"},
    {"code": "MATH", "name": "Mathematics", "name_hi": "गणित"},
    {"code": "PHY", "name": "Physics", "name_hi": "भौतिकी"},
    {"code": "CHEM", "name": "Chemistry", "name_hi": "रसायन विज्ञान"},
    {"code": "HUM", "name": "Humanities", "name_hi": "मानविकी"},
)

COURSE_TITLES: dict[str, tuple[tuple[str, str], ...]] = {
    "CSE": (
        ("Data Structures", "डेटा संरचनाएँ"),
        ("Algorithms", "कलन विधि"),
        ("Operating Systems", "ऑपरेटिंग सिस्टम"),
        ("Databases", "डेटाबेस"),
        ("Machine Learning", "मशीन लर्निंग"),
        ("Computer Networks", "कंप्यूटर नेटवर्क"),
        ("Compiler Design", "कंपाइलर डिज़ाइन"),
        ("Distributed Systems", "वितरित तंत्र"),
    ),
    "ECE": (
        ("Signals and Systems", "संकेत और तंत्र"),
        ("Digital Electronics", "डिजिटल इलेक्ट्रॉनिक्स"),
        ("Control Systems", "नियंत्रण तंत्र"),
        ("VLSI Design", "वीएलएसआई डिज़ाइन"),
        ("Communication Systems", "संचार प्रणाली"),
        ("Embedded Systems", "एम्बेडेड सिस्टम"),
        ("Wireless Networks", "वायरलेस नेटवर्क"),
        ("Robotics", "रोबोटिक्स"),
    ),
    "ME": (
        ("Thermodynamics", "ऊष्मागतिकी"),
        ("Fluid Mechanics", "द्रव यांत्रिकी"),
        ("Manufacturing", "विनिर्माण"),
        ("Machine Design", "मशीन डिज़ाइन"),
        ("Heat Transfer", "ऊष्मा स्थानांतरण"),
        ("CAD CAM", "कैड कैम"),
        ("Automobile Engineering", "ऑटोमोबाइल अभियांत्रिकी"),
        ("Industrial Engineering", "औद्योगिक अभियांत्रिकी"),
    ),
    "CE": (
        ("Structural Analysis", "संरचना विश्लेषण"),
        ("Geotechnical Engineering", "भूतकनीकी अभियांत्रिकी"),
        ("Transportation", "परिवहन"),
        ("Surveying", "सर्वेक्षण"),
        ("Concrete Technology", "कंक्रीट प्रौद्योगिकी"),
        ("Hydraulics", "द्रव चालिकी"),
        ("Environmental Engineering", "पर्यावरण अभियांत्रिकी"),
        ("Construction Management", "निर्माण प्रबंधन"),
    ),
    "MATH": (
        ("Linear Algebra", "रैखिक बीजगणित"),
        ("Probability", "प्रायिकता"),
        ("Real Analysis", "वास्तविक विश्लेषण"),
        ("Numerical Methods", "संख्यात्मक विधियाँ"),
        ("Discrete Math", "विविक्त गणित"),
        ("Optimization", "इष्टतमीकरण"),
        ("Graph Theory", "ग्राफ सिद्धांत"),
        ("Mathematical Modelling", "गणितीय मॉडलिंग"),
    ),
    "PHY": (
        ("Classical Mechanics", "चिरसम्मत यांत्रिकी"),
        ("Electromagnetism", "विद्युतचुंबकत्व"),
        ("Quantum Physics", "क्वांटम भौतिकी"),
        ("Optics", "प्रकाशिकी"),
        ("Statistical Physics", "सांख्यिकीय भौतिकी"),
        ("Solid State Physics", "ठोस अवस्था भौतिकी"),
        ("Nuclear Physics", "नाभिकीय भौतिकी"),
        ("Astrophysics", "खगोल भौतिकी"),
    ),
    "CHEM": (
        ("Organic Chemistry", "कार्बनिक रसायन"),
        ("Inorganic Chemistry", "अकार्बनिक रसायन"),
        ("Physical Chemistry", "भौतिक रसायन"),
        ("Analytical Chemistry", "विश्लेषणात्मक रसायन"),
        ("Polymer Chemistry", "बहुलक रसायन"),
        ("Spectroscopy", "स्पेक्ट्रमिकी"),
        ("Medicinal Chemistry", "औषधीय रसायन"),
        ("Green Chemistry", "हरित रसायन"),
    ),
    "HUM": (
        ("Academic Writing", "अकादमिक लेखन"),
        ("Indian History", "भारतीय इतिहास"),
        ("Ethics", "नीतिशास्त्र"),
        ("Economics", "अर्थशास्त्र"),
        ("Psychology", "मनोविज्ञान"),
        ("Public Policy", "सार्वजनिक नीति"),
        ("Sociology", "समाजशास्त्र"),
        ("Philosophy", "दर्शनशास्त्र"),
    ),
}

ACADEMIC_YEAR = 2025
SEMESTER = 1
MAX_SEMESTER = 8
TERM_START = date(2025, 8, 1)
ATTENDANCE_SESSIONS = 6
MIN_STUDENTS = 500
MAX_STUDENTS = 1000
DEFAULT_STUDENTS = 750
FACULTY_PER_DEPARTMENT = 6
ADMIN_COUNT = 8
POISONED_DOCUMENT_COUNT = 8
