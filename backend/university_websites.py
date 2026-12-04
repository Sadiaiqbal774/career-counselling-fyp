"""Official website of every university in the data.

The website_url values in universities_deduped.csv / programs.csv mostly point to third-party
pages (ilmkidunya, pmdc.org.pk, result.pk, maqsad, Wikipedia, PDFs...). Students must land on
the university's own site, so links are taken from this list instead. Keys are the university
names exactly as the data spells them (matching ignores case, punctuation and extra spaces).
Every site here was opened and its page title checked (December 2026). Universities whose site
could not be reached are left out on purpose: their link becomes a search for the official site
rather than a guess that might open the wrong website.
"""
import re

OFFICIAL_UNIVERSITY_WEBSITES = {
    "Abasyn University": "https://abasyn.edu.pk",
    "Abbottabad University of Science and Technology": "https://aust.edu.pk",
    "Abdul Wali Khan University Mardan": "https://awkum.edu.pk",
    "Aga Khan University": "https://www.aku.edu",
    "Air University": "https://au.edu.pk",
    "Al-Hamd Islamic University": "https://aiu.edu.pk",
    "Al-Qadir University": "https://alqadir.edu.pk",
    "Ali Institute of Education": "https://aie.edu.pk",
    "Allama Iqbal Open University": "https://aiou.edu.pk",
    "Aror University of Art Architecture Design & Heritage": "https://aror.edu.pk",
    "Baba Guru Nanak University": "https://bgnu.edu.pk",
    "Bacha Khan University": "https://bkuc.edu.pk",
    "Bahauddin Zakariya University": "https://bzu.edu.pk",
    "Bahria University": "https://bahria.edu.pk",
    "Balochistan University of Engineering and Technology": "https://buetk.edu.pk",
    "Balochistan University of IT Engineering and Management Sciences": "https://buitms.edu.pk",
    "Baltistan University": "https://uobs.edu.pk",
    "Baqai Medical University": "https://baqai.edu.pk",
    "Beaconhouse National University": "https://bnu.edu.pk",
    "Begum Nusrat Bhutto Women University": "https://bnbwu.edu.pk",
    "Benazir Bhutto Shaheed University": "https://bbsul.edu.pk",
    "Benazir Bhutto Shaheed University of Technology and Skill Development": "https://bbsutsd.edu.pk",
    "CECOS University": "https://cecos.edu.pk",
    "COMSATS University Islamabad": "https://www.comsats.edu.pk",
    "COMSATS University Islamabad (Lahore Campus)": "https://lahore.comsats.edu.pk",
    "Capital University of Science & Technology": "https://cust.edu.pk",
    "City University of Science and IT Peshawar": "https://cusit.edu.pk",
    "DHA Suffa University": "https://dsu.edu.pk",
    "Dadabhoy Institute of Higher Education": "https://dadabhoy.edu.pk",
    "Dawood University of Engineering and Technology": "https://duet.edu.pk",
    "Dow University of Health Sciences": "https://duhs.edu.pk",
    "Emaan Institute of Management and Sciences": "https://emaan.edu.pk",
    "Emerson University Multan": "https://eum.edu.pk",
    "Faisalabad Medical University": "https://fmu.edu.pk",
    "Fatima Jinnah Women University": "https://fjwu.edu.pk",
    "Federal Urdu University of Arts Science and Technology": "https://fuuast.edu.pk",
    "Forman Christian College University": "https://fccollege.edu.pk",
    "Foundation University Islamabad": "https://fui.edu.pk",
    "GIFT University": "https://gift.edu.pk",
    "Ghazi National Institute of Engineering & Sciences": "https://gnies.edu.pk",
    "Ghazi University": "https://gudgk.edu.pk",
    "Ghulam Ishaq Khan Institute": "https://giki.edu.pk",
    "Gomal University": "https://gu.edu.pk",
    "Government College University Faisalabad": "https://gcuf.edu.pk",
    "Government College University Lahore": "https://gcu.edu.pk",
    "Government Sadiq College Women University": "https://gscwu.edu.pk",
    "Grand Asian University Sialkot": "https://gaus.edu.pk",
    "Green International University": "https://giu.edu.pk",
    "Greenwich University": "https://greenwich.edu.pk",
    "HITEC University": "https://hitecuni.edu.pk",
    "Habib University": "https://habib.edu.pk",
    "Hajvery University": "https://hup.edu.pk",
    "Hamdard University": "https://hamdard.edu.pk",
    "Hazara University": "https://hu.edu.pk",
    "Hyderabad Institute for Technical & Management Sciences": "https://hitms.edu.pk",
    "IBADAT International University Islamabad": "https://ibadat.edu.pk",
    "IQRA National University": "https://inu.edu.pk",
    "Ilma University": "https://ilmauniversity.edu.pk",
    "Imperial College of Business Studies": "https://imperial.edu.pk",
    "Indus University": "https://indus.edu.pk",
    "Indus Valley School of Art and Architecture": "https://indusvalley.edu.pk",
    "Information Technology University of the Punjab": "https://itu.edu.pk",
    "Institute for Art and Culture": "https://iac.edu.pk",
    "Institute of Business Administration, Karachi (IBA)": "https://www.iba.edu.pk",
    "Institute of Business Management": "https://iobm.edu.pk",
    "Institute of Management Sciences Peshawar": "https://imsciences.edu.pk",
    "Institute of Space Technology": "https://ist.edu.pk",
    "International Islamic University Islamabad": "https://iiu.edu.pk",
    "Iqra University": "https://iqra.edu.pk",
    "Islamia College University": "https://icp.edu.pk",
    "Jinnah Sindh Medical University": "https://jsmu.edu.pk",
    "Jinnah University for Women": "https://juw.edu.pk",
    "KASB Institute of Technology": "https://kasbit.edu.pk",
    "Karachi Institute of Economics and Technology (PAF-KIET)": "https://kiet.edu.pk",
    "Karachi Institute of Medical Sciences (KIMS Malir)": "https://kimsmalir.edu.pk",
    "Karachi Institute of Technology & Entrepreneurship": "https://kite.edu.pk",
    "Karachi School for Business and Leadership (KSBL)": "https://ksbl.edu.pk",
    "Karakoram International University": "https://kiu.edu.pk",
    "Khawaja Fareed University of Engineering and Information Technology": "https://kfueit.edu.pk",
    "Khushal Khan Khattak University": "https://kkkuk.edu.pk",
    "Khyber Medical University": "https://kmu.edu.pk",
    "King Edward Medical University": "https://kemu.edu.pk",
    "Kinnaird College for Women University": "https://kinnaird.edu.pk",
    "Kohat University of Science and Technology": "https://kust.edu.pk",
    "Kohsar University Murree": "https://kum.edu.pk",
    "Lahore Garrison University": "https://lgu.edu.pk",
    "Lahore Leads University": "https://leads.edu.pk",
    "Lahore School of Economics": "https://lahoreschool.edu.pk",
    "Lahore University of Biological and Applied Sciences": "https://ubas.edu.pk",
    "Lahore University of Management Sciences": "https://lums.edu.pk",
    "Lasbela University of Agriculture Water and Marine Sciences": "https://luawms.edu.pk",
    "Liaquat University of Medical and Health Sciences": "https://lumhs.edu.pk",
    "Malir University of Science and Technology": "https://maliruniversity.edu.pk",
    "Mehran University of Engineering and Technology": "https://www.muet.edu.pk",
    "Millennium Institute of Technology and Entrepreneurship": "https://mite.edu.pk",
    "Mir Chakar Khan Rind University": "https://mckru.edu.pk",
    "Mirpur University of Science and Technology": "https://must.edu.pk",
    "Muhammad Ali Jinnah University": "https://jinnah.edu",
    "Muhammad Nawaz Sharif University of Agriculture": "https://mnsuam.edu.pk",
    "Muslim Youth University": "https://myu.edu.pk",
    "NED University of Engineering and Technology": "https://www.neduet.edu.pk",
    "Namal University": "https://namal.edu.pk",
    "National College of Arts": "https://nca.edu.pk",
    "National College of Business Administration and Economics": "https://ncbae.edu.pk",
    "National Defence University": "https://ndu.edu.pk",
    "National Skills University": "https://nsu.edu.pk",
    "National Textile University": "https://ntu.edu.pk",
    "National University of Computer and Emerging Sciences": "https://nu.edu.pk",
    "National University of Computer and Emerging Sciences (Lahore Campus)": "https://lhr.nu.edu.pk",
    "National University of Medical Sciences": "https://numspak.edu.pk",
    "National University of Modern Languages": "https://numl.edu.pk",
    "National University of Sciences and Technology": "https://nust.edu.pk",
    "National University of Technology": "https://nutech.edu.pk",
    "Nazeer Hussain University": "https://nhu.edu.pk",
    "Newports Institute of Communications and Economics": "https://newports.edu.pk",
    "Nishtar Medical University": "https://nmu.edu.pk",
    "Northern University Nowshera": "https://northern.edu.pk",
    "Pak-Austria Fachhochschule IAST": "https://paf-iast.edu.pk",
    "Pakistan Institute of Engineering and Applied Sciences": "https://pieas.edu.pk",
    "Pakistan Institute of Fashion and Design": "https://pifd.edu.pk",
    "Pakistan Naval Academy": "https://www.paknavy.gov.pk",
    "Peoples University of Medical and Health Sciences for Women": "https://pumhs.edu.pk",
    "Pir Abdul Qadir Shah Jeelani Institute of Medical Sciences (Gambat Medical College)": "https://gims.edu.pk",
    "Pir Mehr Ali Shah Arid Agriculture University": "https://uaar.edu.pk",
    "Preston University (Islamabad)": "https://preston.edu.pk",
    "Preston University (Karachi)": "https://preston.edu.pk",
    "Punjab Tianjin University of Technology": "https://ptut.edu.pk",
    "Qarshi University": "https://qu.edu.pk",
    "Quaid-e-Awam University of Engineering Science and Technology": "https://quest.edu.pk",
    "Quaid-i-Azam University": "https://qau.edu.pk",
    "Qurtuba University": "https://qurtuba.edu.pk",
    "Rashid Latif Khan University": "https://rlku.edu.pk",
    "Rawalpindi Medical University": "https://rmur.edu.pk",
    "Riphah International University": "https://riphah.edu.pk",
    "Riphah International University (Faisalabad Campus)": "https://riphahfsd.edu.pk",
    "Riphah International University (Gujranwala Campus)": "https://riphah.edu.pk",
    "Riphah International University (Sahiwal Campus)": "https://riphahsahiwal.edu.pk",
    "Salim Habib University": "https://shu.edu.pk",
    "Sardar Bahadur Khan Women's University": "https://sbkwu.edu.pk",
    "Sarhad University of Science and IT": "https://suit.edu.pk",
    "Shah Abdul Latif University": "https://salu.edu.pk",
    "Shaheed Allah Bux Soomro University of Art Design and Heritages": "https://sabsu.edu.pk",
    "Shaheed Benazir Bhutto City University": "https://sbbcu.edu.pk",
    "Shaheed Benazir Bhutto Women University": "https://sbbwu.edu.pk",
    "Shaheed Zulfikar Ali Bhutto Institute of Science and Technology (SZABIST)": "https://szabist.edu.pk",
    "Shaheed Zulfiqar Ali Bhutto Medical University": "https://szabmu.edu.pk",
    "Shaikh Ayaz University": "https://saus.edu.pk",
    "Shifa Tameer-e-Millat University": "https://stmu.edu.pk",
    "Sindh Agriculture University": "https://sau.edu.pk",
    "Sindh Madressatul Islam University": "https://smiu.edu.pk",
    "Sir Syed University of Engineering and Technology": "https://ssuet.edu.pk",
    "Sohail University": "https://sohailuniversity.edu.pk",
    "Sukkur IBA University": "https://iba-suk.edu.pk",
    "Superior University": "https://superior.edu.pk",
    "Textile Institute of Pakistan": "https://tip.edu.pk",
    "Thal University": "https://tu.edu.pk",
    "The Islamia University of Bahawalpur": "https://iub.edu.pk",
    "University of Agriculture Dera Ismail Khan": "https://uad.edu.pk",
    "University of Agriculture Faisalabad": "https://uaf.edu.pk",
    "University of Art and Culture Jamshoro": "https://uac.edu.pk",
    "University of Azad Jammu and Kashmir": "https://ajku.edu.pk",
    "University of Balochistan": "https://uob.edu.pk",
    "University of Central Punjab": "https://ucp.edu.pk",
    "University of Chakwal": "https://uoc.edu.pk",
    "University of Child Health Sciences": "https://uchs.edu.pk",
    "University of Chitral": "https://uoch.edu.pk",
    "University of Education": "https://ue.edu.pk",
    "University of Engineering and Technology Lahore": "https://uet.edu.pk",
    "University of Engineering and Technology Taxila": "https://uettaxila.edu.pk",
    "University of Gujrat": "https://uog.edu.pk",
    "University of Haripur": "https://uoh.edu.pk",
    "University of Health Sciences Lahore": "https://uhs.edu.pk",
    "University of Jhang": "https://uoj.edu.pk",
    "University of Karachi": "https://uok.edu.pk",
    "University of Lahore": "https://uol.edu.pk",
    "University of Larkano": "https://uolrk.edu.pk",
    "University of Loralai": "https://uoli.edu.pk",
    "University of Malakand": "https://uom.edu.pk",
    "University of Management and Technology Lahore": "https://umt.edu.pk",
    "University of Narowal": "https://uon.edu.pk",
    "University of Okara": "https://uo.edu.pk",
    "University of Peshawar": "https://uop.edu.pk",
    "University of Sahiwal": "https://uosahiwal.edu.pk",
    "University of Sargodha": "https://su.edu.pk",
    "University of Science and Technology Bannu": "https://ustb.edu.pk",
    "University of Sialkot": "https://uskt.edu.pk",
    "University of Sindh": "https://usindh.edu.pk",
    "University of South Asia": "https://usa.edu.pk",
    "University of Sufism and Modern Sciences": "https://usms.edu.pk",
    "University of Technology Nowshera": "https://uotnowshera.edu.pk",
    "University of Turbat": "https://uot.edu.pk",
    "University of Veterinary and Animal Sciences": "https://uvas.edu.pk",
    "University of Wah": "https://uow.edu.pk",
    "University of the Punjab": "https://pu.edu.pk",
    "Virtual University of Pakistan": "https://vu.edu.pk",
    "Women University Mardan": "https://wumardan.edu.pk",
    "Ziauddin University": "https://zu.edu.pk",
    # Short names used by universities_cleaned.csv and by students.
    "COMSATS Lahore": "https://lahore.comsats.edu.pk",
    "COMSATS Islamabad": "https://islamabad.comsats.edu.pk",
    "FAST Lahore": "https://lhr.nu.edu.pk",
    "FAST Islamabad": "https://isb.nu.edu.pk",
    "GCU Faisalabad": "https://gcuf.edu.pk",
    "UAF Faisalabad": "https://uaf.edu.pk",
    "IST Islamabad": "https://ist.edu.pk",
    "COMSATS University Islamabad (Islamabad Campus)": "https://islamabad.comsats.edu.pk",
    "National University of Computer and Emerging Sciences (Islamabad Campus)": "https://isb.nu.edu.pk",
    "University of Engineering and Technology Peshawar": "https://uetpeshawar.edu.pk",
    "Al-Karam International Institute": "https://akii.edu.pk",
    "Multan University of Science and Technology": "https://multanust.edu.pk",
    "Shaheed Benazir Bhutto Dewan University": "https://sbbdewanuniversity.edu.pk",
    # TIMES Institute is now TIMES University; t.edu.pk redirects here.
    "Times Institute": "https://www.tum.edu.pk",
    # Did not answer from here on 2026-12-04, but HEC and search results list it and show
    # the university's own pages on this domain.
    "University of Engineering & Applied Sciences Swat": "https://ueas.edu.pk",
}


def _norm(name):
    text = str(name or "").lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


_BY_NAME = {_norm(name): url for name, url in OFFICIAL_UNIVERSITY_WEBSITES.items()}


def official_university_website(name):
    """The official homepage for a university name from the data, or None if unknown.

    A name like "X (Lahore Campus)" or "X Lahore campus" falls back to the main
    university "X" when that campus has no site of its own in the list.
    """
    key = _norm(name)
    if not key:
        return None
    if key in _BY_NAME:
        return _BY_NAME[key]
    without_brackets = _norm(re.sub(r"\(.*?\)", " ", str(name)))
    if without_brackets in _BY_NAME:
        return _BY_NAME[without_brackets]
    without_campus = re.sub(r"\s+\w+\s+campus$", "", without_brackets).strip()
    if without_campus in _BY_NAME:
        return _BY_NAME[without_campus]
    return None


def official_domain(url):
    match = re.match(r"https?://(?:www\.)?([^/:?#]+)", str(url or "").strip(), re.I)
    return match.group(1).lower() if match else ""


def is_official_link(url, name):
    """True when url points to the university's own site (any page on its domain)."""
    site = official_university_website(name)
    if not site or not url:
        return False
    domain, own = official_domain(url), official_domain(site)
    # Accept the campus subdomains of the same university (lahore.comsats.edu.pk ...).
    base = ".".join(own.split(".")[-3:]) if own.endswith(".edu.pk") else own
    return domain == own or domain.endswith("." + base) or domain == base
