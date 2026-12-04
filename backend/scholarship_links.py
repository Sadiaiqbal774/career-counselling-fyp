"""Working apply links and logos for scholarships.

Each link in LINK_FIXES was opened on 2026-12-04: the old one returned 404/500 or did not
connect, the new one loaded. Most point to the provider's home page because the deep page
was removed. Keys are compared without "www.", "http(s)://" and a trailing "/".
"""

import re

LINK_FIXES = {
    "ehsaas.hec.gov.pk": "https://www.hec.gov.pk/english/scholarshipsgrants/Ehsaas/Pages/default.aspx",
    "ignite.org.pk/prime-ministers-national-ict-scholarship-program": "https://ignite.org.pk",
    "zakat.sindh.gov.pk": "https://arazud.sindh.gov.pk",
    "enic-kazakhstan.edu.kz/en/post/181": "https://enic-kazakhstan.edu.kz",
    "aida.mfa.gov.az/en/education/221": "https://aida.mfa.gov.az",
    "studyinsaudi.moe.gov.sa": "https://iu.edu.sa",
    "hbl.com/hbl-foundation": "https://www.hbl.com",
    "lrbt.org.pk": "https://www.lrbt.org",
    "gikialumni.org/scholarships": "https://gikialumni.org",
    "bahria.edu.pk/scholarships/financial-assistance": "https://bahria.edu.pk/scholarships",
    "jc.uetpeshawar.edu.pk/scholarships": "https://www.uetpeshawar.edu.pk",
    "neduet.edu.pk/scholarships": "https://www.neduet.edu.pk",
    "uop.edu.pk/admissions/?q=scholarships": "https://www.uop.edu.pk",
    "sau.edu.pk/financial-aid": "https://sau.edu.pk",
    "muet.edu.pk": "https://www.muet.edu.pk",
    "duet.edu.pk/scholarships-2": "https://duet.edu.pk",
    "numl.edu.pk/scholarship/numl%20support%20fund": "https://www.numl.edu.pk",
    "ue.edu.pk/fao/scholarships": "https://ue.edu.pk",
    "admissions.uow.edu.pk/admissions/scholarships": "https://www.uow.edu.pk",
    "ibt.edu.pk": "https://ilmauniversity.edu.pk",
    # Opened in a browser (the site blocks scripts).
    "pk.emb-japan.go.jp/itpr_en/mext_scholarship.html": "https://www.pk.emb-japan.go.jp/itpr_en/MEXT_Undergrad_Scholarship.html",
    # campuschina.org answered 502; Pakistani students apply for this program through HEC.
    "campuschina.org": "https://www.hec.gov.pk/english/scholarshipsgrants/lao/CGSP/Pages/default.aspx",
}

# Scholarships whose data has no web address at all.
NAME_LINKS = {
    "al-azhar university scholarship": "https://www.azhar.edu.eg",
}


def _key(url):
    text = str(url or "").strip().lower()
    text = re.sub(r"^https?://", "", text)
    text = re.sub(r"^www\.", "", text)
    return text.rstrip("/")


def fixed_link(url, name=""):
    """The working link for a scholarship apply URL (unchanged when it already works)."""
    if "google.com/search" in str(url):
        lower_name = str(name or "").lower()
        for prefix, link in NAME_LINKS.items():
            if lower_name.startswith(prefix):
                return link
        return url
    return LINK_FIXES.get(_key(url), url)


def link_domain(url):
    match = re.match(r"https?://(?:www\.)?([^/:?#]+)", str(url or "").strip(), re.I)
    return match.group(1).lower() if match else ""


def scholarship_logo_url(link):
    """The provider site's icon, from the apply link's domain; '' for a search link."""
    domain = link_domain(link)
    if not domain or domain.startswith("google."):
        return ""
    return f"https://www.google.com/s2/favicons?sz=128&domain={domain}"
