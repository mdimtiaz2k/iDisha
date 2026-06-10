from __future__ import annotations

from dataclasses import dataclass, field


# Student-friendly vocabulary per cluster used in interest/aspiration matching.
CLUSTER_INTEREST_KEYWORDS: dict[str, list[str]] = {
    "Computer Science · Systems": [
        "software", "programming", "coding", "computer", "tech", "developer",
        "development", "engineering", "algorithm", "website", "app", "internet",
        "cyber", "data", "cloud", "network", "java", "python",
    ],
    "Electrical / Energy Engineering": [
        "electrical", "electronics", "circuit", "power", "energy", "hardware",
        "embedded", "renewable", "solar", "grid", "wiring", "battery",
    ],
    "Mechatronics & Embedded Systems": [
        "robotics", "robot", "electronics", "embedded", "hardware", "iot",
        "mechanical", "automation", "drone", "manufacturing", "arduino",
    ],
    "Biomedical & Life Sciences": [
        "biology", "research", "laboratory", "biotech", "pharma", "genetics",
        "chemistry", "molecular", "clinical", "biochemistry", "microbiology",
    ],
    "Commerce & Finance": [
        "finance", "business", "accounting", "commerce", "money", "investment",
        "banking", "economics", "market", "trade", "entrepreneur", "startup",
    ],
    "Public Policy · Energy & Infra": [
        "policy", "governance", "development", "infrastructure", "planning",
        "ngo", "community", "government", "social work", "public service",
    ],
    "Design & Creative Arts": [
        "design", "art", "drawing", "creative", "visual", "graphics",
        "animation", "photography", "fashion", "sketch", "illustration",
    ],
    "Medical · NEET pathway": [
        "medicine", "hospital", "patient", "health", "surgery", "biology",
        "anatomy", "clinical", "healthcare", "physiology", "neet",
    ],
    "Agriculture & Environment": [
        "agriculture", "farming", "plants", "nature", "soil", "crops",
        "ecology", "forest", "environment", "wildlife", "botany",
    ],
    "Law & Governance": [
        "law", "justice", "court", "rights", "constitution", "administration",
        "politics", "government", "legal", "advocate",
    ],
    "Teaching & Education": [
        "teaching", "education", "learning", "tutoring", "training",
        "mentor", "academic", "school", "students",
    ],
    "Media & Communication": [
        "media", "journalism", "writing", "content", "video", "film",
        "youtube", "communication", "news", "blogging", "advertising",
    ],
}

# When a student's aspiration directly maps to a cluster, give a strong bonus.
ASPIRATION_KEYWORDS: dict[str, list[str]] = {
    "Computer Science · Systems": [
        "software", "programming", "coding", "developer", "computer", "tech",
        "it", "data science", "machine learning", "artificial intelligence",
    ],
    "Electrical / Energy Engineering": [
        "electrical", "electronics", "power", "energy", "embedded",
    ],
    "Mechatronics & Embedded Systems": [
        "robotics", "robot", "embedded", "automation", "iot", "mechatronics",
    ],
    "Biomedical & Life Sciences": [
        "research", "biotech", "biology", "pharma", "genetics", "scientist",
    ],
    "Commerce & Finance": [
        "business", "finance", "accounting", "ca", "banker", "commerce", "startup",
    ],
    "Public Policy · Energy & Infra": [
        "ias", "upsc", "civil service", "policy", "government official", "ngo",
    ],
    "Design & Creative Arts": [
        "design", "designer", "artist", "creative", "ux", "ui", "animation",
        "architect", "fashion",
    ],
    "Medical · NEET pathway": [
        "doctor", "medicine", "neet", "mbbs", "surgeon", "dentist", "nurse",
    ],
    "Agriculture & Environment": [
        "agriculture", "farming", "environment", "ecology", "agri",
    ],
    "Law & Governance": [
        "lawyer", "law", "advocate", "judge", "ias", "ips", "upsc",
    ],
    "Teaching & Education": [
        "teacher", "teaching", "education", "professor", "lecturer",
    ],
    "Media & Communication": [
        "journalist", "media", "film", "youtube", "content creator", "news",
    ],
}


CAREER_CLUSTERS = [
    "Electrical / Energy Engineering",
    "Mechatronics & Embedded Systems",
    "Computer Science · Systems",
    "Biomedical & Life Sciences",
    "Commerce & Finance",
    "Public Policy · Energy & Infra",
    "Design & Creative Arts",
    "Medical · NEET pathway",
    "Agriculture & Environment",
    "Law & Governance",
    "Teaching & Education",
    "Media & Communication",
]

CLUSTER_META: dict[str, dict] = {
    "Electrical / Energy Engineering": {
        "sample_roles": ["Power Systems Engineer", "Renewable Energy Engineer", "Embedded Systems Engineer"],
        "entry_paths": ["JEE → IIT/NIT EE", "GATE → PSU", "Diploma → BE lateral"],
        "riasec_primary": ["R", "I"],
        "stream_fit": ["science_pcm"],
        "math_min": 70, "physics_min": 65,
    },
    "Mechatronics & Embedded Systems": {
        "sample_roles": ["Robotics Engineer", "IoT Engineer", "Control Systems Engineer"],
        "entry_paths": ["JEE → IIT/NIT ME/ECE", "Diploma → AICTE lateral", "Polytechnic → BE"],
        "riasec_primary": ["R", "I"],
        "stream_fit": ["science_pcm"],
        "math_min": 65, "physics_min": 60,
    },
    "Computer Science · Systems": {
        "sample_roles": ["Backend Engineer", "Systems Engineer", "DevOps"],
        "entry_paths": ["JEE → CSE", "BCA → MCA", "B.Sc CS → Industry"],
        "riasec_primary": ["I", "C"],
        "stream_fit": ["science_pcm", "science_pcb"],
        "math_min": 70, "physics_min": 0,
    },
    "Biomedical & Life Sciences": {
        "sample_roles": ["Bioinformatician", "Lab Researcher", "Biomedical Engineer"],
        "entry_paths": ["B.Sc Biology/Biotech", "NEET → B.Pharma", "IIT JAM → Life Sciences"],
        "riasec_primary": ["I", "S"],
        "stream_fit": ["science_pcb"],
        "math_min": 50, "biology_min": 70,
    },
    "Commerce & Finance": {
        "sample_roles": ["CA", "Investment Analyst", "Finance Manager"],
        "entry_paths": ["B.Com → CA/CMA", "BBA → MBA Finance", "BCom → CFP"],
        "riasec_primary": ["C", "E"],
        "stream_fit": ["commerce"],
        "math_min": 0,
    },
    "Public Policy · Energy & Infra": {
        "sample_roles": ["Policy Analyst", "Infra Planner (PSU)", "Energy Researcher"],
        "entry_paths": ["UG (Phys/Eco) → MA Public Policy", "BA → IAS", "Engg → Management"],
        "riasec_primary": ["S", "I"],
        "stream_fit": ["science_pcm", "arts", "commerce"],
        "math_min": 0,
    },
    "Design & Creative Arts": {
        "sample_roles": ["UX Designer", "Graphic Designer", "Architect"],
        "entry_paths": ["NID / NIFT entrance", "B.Arch", "B.Des → M.Des"],
        "riasec_primary": ["A", "I"],
        "stream_fit": ["arts", "science_pcm", "science_pcb"],
        "math_min": 0,
    },
    "Medical · NEET pathway": {
        "sample_roles": ["MBBS Doctor", "Dentist", "AYUSH Practitioner"],
        "entry_paths": ["NEET UG → MBBS", "NEET UG → BDS", "NEET UG → BAMS/BHMS"],
        "riasec_primary": ["S", "I"],
        "stream_fit": ["science_pcb"],
        "biology_min": 70, "math_min": 0,
    },
    "Agriculture & Environment": {
        "sample_roles": ["Agronomist", "Environmental Scientist", "Agricultural Officer"],
        "entry_paths": ["B.Sc Agriculture", "B.Sc Environmental Science", "ICAR entrance"],
        "riasec_primary": ["R", "I"],
        "stream_fit": ["science_pcb", "science_pcm"],
        "math_min": 0,
    },
    "Law & Governance": {
        "sample_roles": ["Advocate", "IPS/IAS Officer", "Legal Analyst"],
        "entry_paths": ["BA LLB → Enrollment", "BA → UPSC/State PCS", "LLB → LLM"],
        "riasec_primary": ["S", "E"],
        "stream_fit": ["arts", "commerce", "science_pcm", "science_pcb"],
        "math_min": 0,
    },
    "Teaching & Education": {
        "sample_roles": ["School Teacher", "College Lecturer", "Education Researcher"],
        "entry_paths": ["B.Ed after UG", "NET/SET for College", "M.Ed → PhD"],
        "riasec_primary": ["S", "A"],
        "stream_fit": ["arts", "science_pcm", "science_pcb", "commerce"],
        "math_min": 0,
    },
    "Media & Communication": {
        "sample_roles": ["Journalist", "Content Creator", "PR Manager"],
        "entry_paths": ["BA Mass Comm", "IIMC entrance", "BMM → Post-grad"],
        "riasec_primary": ["A", "S"],
        "stream_fit": ["arts", "commerce"],
        "math_min": 0,
    },
}


@dataclass
class StudentProfileInput:
    riasec_scores: dict[str, float] = field(default_factory=dict)
    big5_scores: dict[str, float] = field(default_factory=dict)
    academic_scores: dict[str, float] = field(default_factory=dict)
    stream: str | None = None
    ses_level: str | None = None
    location_type: str | None = None
    interests: list[str] = field(default_factory=list)
    aspirations: str = ""


@dataclass
class RankedCareer:
    cluster: str
    path_score: float
    score_a: float
    score_b: float
    score_c: float
    rank: int
    confidence_band: str
    sample_roles: list[str]
    entry_paths: list[str]
    rule_trace: dict = field(default_factory=dict)


class CareerRanker:
    def __init__(self) -> None:
        self.rules = self._load_rules()

    def rank(self, profile: StudentProfileInput, top_k: int = 5) -> list[RankedCareer]:
        scores: list[tuple[str, float, float, float, float, dict]] = []

        for cluster in CAREER_CLUSTERS:
            score_a, trace_a = self._compute_score_a(profile, cluster)
            score_b, trace_b = self._compute_score_b(profile, cluster)
            score_c = self._compute_score_c(profile, cluster)
            raw = 0.4 * score_a + 0.35 * score_b + 0.25 * score_c
            adjusted = self._care_loop(raw, profile, cluster)
            rule_trace = {"score_a": trace_a, "score_b": trace_b, "care_adjusted": adjusted != raw}
            scores.append((cluster, adjusted, score_a, score_b, score_c, rule_trace))

        scores.sort(key=lambda x: x[1], reverse=True)

        results: list[RankedCareer] = []
        for rank_idx, (cluster, path_score, sa, sb, sc, trace) in enumerate(scores[:top_k], start=1):
            meta = CLUSTER_META[cluster]
            results.append(RankedCareer(
                cluster=cluster,
                path_score=round(path_score, 4),
                score_a=round(sa, 4),
                score_b=round(sb, 4),
                score_c=round(sc, 4),
                rank=rank_idx,
                confidence_band=self._determine_confidence_band(path_score),
                sample_roles=meta["sample_roles"],
                entry_paths=meta["entry_paths"],
                rule_trace=trace,
            ))
        return results

    def _compute_score_a(self, profile: StudentProfileInput, cluster: str) -> tuple[float, dict]:
        meta = CLUSTER_META[cluster]
        score = 0.3
        trace: dict = {}

        stream = profile.stream or "undecided"
        stream_fits = meta.get("stream_fit", [])
        if stream in stream_fits:
            score += 0.3
            trace["stream_match"] = True
        elif "undecided" == stream:
            score += 0.1
            trace["stream_undecided"] = True

        math_score = profile.academic_scores.get("math", 0)
        math_min = meta.get("math_min", 0)
        if math_min > 0 and math_score >= math_min:
            score += min(0.2, (math_score - math_min) / 100)
            trace["math_pass"] = math_score
        elif math_min > 0 and math_score < math_min:
            score -= 0.10
            trace["math_fail"] = math_score

        bio_score = profile.academic_scores.get("biology", 0)
        bio_min = meta.get("biology_min", 0)
        if bio_min > 0 and bio_score >= bio_min:
            score += 0.15
            trace["biology_pass"] = bio_score

        physics_score = profile.academic_scores.get("physics", 0)
        physics_min = meta.get("physics_min", 0)
        if physics_min > 0 and physics_score >= physics_min:
            score += 0.1
            trace["physics_pass"] = physics_score

        return max(0.0, min(1.0, score)), trace

    def _compute_score_b(self, profile: StudentProfileInput, cluster: str) -> tuple[float, dict]:
        meta = CLUSTER_META[cluster]
        riasec_primary = meta.get("riasec_primary", [])
        score = 0.2
        trace: dict = {}

        for code in riasec_primary:
            code_score = profile.riasec_scores.get(code, 0.0)
            score += code_score * 0.3
            trace[f"riasec_{code}"] = code_score

        interests_str = " ".join(profile.interests).lower() + " " + profile.aspirations.lower()

        # Build keyword set: cluster name words + individual role words + domain vocab
        role_words = {w for r in meta["sample_roles"] for w in r.lower().split() if len(w) > 3}
        cluster_words = {w for w in cluster.lower().split() if len(w) > 3}
        domain_words = set(CLUSTER_INTEREST_KEYWORDS.get(cluster, []))
        all_keywords = role_words | cluster_words | domain_words
        matches = sum(1 for kw in all_keywords if kw in interests_str)
        interest_bonus = min(0.2, matches * 0.04)
        score += interest_bonus
        trace["interest_matches"] = matches

        # Strong aspiration bonus — when student explicitly states this career direction
        aspiration_kws = ASPIRATION_KEYWORDS.get(cluster, [])
        aspiration_text = profile.aspirations.lower()
        if any(kw in aspiration_text for kw in aspiration_kws):
            score += 0.20
            trace["aspiration_match"] = True

        return max(0.0, min(1.0, score)), trace

    def _compute_score_c(self, profile: StudentProfileInput, cluster: str) -> float:
        score = 0.5
        meta = CLUSTER_META[cluster]

        ses_level = profile.ses_level or "medium"
        if ses_level == "low" and cluster in ["Electrical / Energy Engineering", "Computer Science · Systems"]:
            score -= 0.1
        elif ses_level == "low" and cluster in ["Teaching & Education", "Agriculture & Environment"]:
            score += 0.1

        location = profile.location_type or "semi_urban"
        if location == "rural" and cluster in ["Agriculture & Environment", "Teaching & Education"]:
            score += 0.1
        elif location == "rural" and cluster in ["Design & Creative Arts", "Media & Communication"]:
            score -= 0.1

        return max(0.0, min(1.0, score))

    def _care_loop(self, raw_score: float, profile: StudentProfileInput, cluster: str) -> float:
        if profile.stream == "undecided":
            return raw_score * 0.9
        return raw_score

    def _determine_confidence_band(self, score: float) -> str:
        if score >= 0.75:
            return "high"
        if score >= 0.60:
            return "medium"
        if score >= 0.45:
            return "watch"
        return "low"

    def _load_rules(self) -> dict:
        return CLUSTER_META
