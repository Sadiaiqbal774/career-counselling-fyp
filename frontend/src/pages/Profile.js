import { useEffect, useMemo, useState } from 'react';
import { GraduationCap, ShieldCheck, Sun, UserRound } from 'lucide-react';
import { toast } from 'react-hot-toast';

import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import supabase from '../lib/supabase';
import { validateFullName } from '../lib/nameValidation';
import { readThemeSettings, saveThemeSettings, applyTheme } from '../lib/theme';
import interestExamples from '../data/interestExamples.json';
import { getProfileCompletion, saveUserProfile, readUserProfile } from '../data/userData';
import './Profile.css';

const EMPTY_PROFILE = {
  fullName: '', email: '', phone: '', city: '', school: '', marks: '', intermediateMarks: '',
  intermediateGroup: '', entryTest: 'None', entryTestScore: '',
  academicLevel: 'Intermediate', preferredField: 'Technology', interests: '', notes: '',
};
const interestStatements = Object.values(interestExamples).flat();
const pakistaniCities = [
  'Islamabad', 'Lahore', 'Karachi', 'Rawalpindi', 'Faisalabad', 'Multan', 'Peshawar', 'Quetta',
  'Hyderabad', 'Gujranwala', 'Sialkot', 'Bahawalpur', 'Sargodha', 'Sukkur', 'Larkana', 'Abbottabad',
  'Mardan', 'Sahiwal', 'Okara', 'Gujrat', 'Jhelum', 'Wah Cantt', 'Taxila', 'Kohat', 'Bannu',
  'Dera Ghazi Khan', 'Dera Ismail Khan', 'Nawabshah', 'Mirpur (AJK)', 'Muzaffarabad', 'Gilgit',
  'Skardu', 'Swat', 'Chitral', 'Sheikhupura', 'Jhang', 'Nankana Sahib', 'Rahim Yar Khan',
];
const REQUIRED_FIELDS = { 1: ['fullName', 'email', 'phone', 'city', 'school'], 2: ['marks', 'intermediateMarks'] };
const profileStorageKey = (userId) => `career-guide-profile-${userId}`;

function readLocalProfile(userId) {
  return readUserProfile(userId);
}

function Profile() {
  const navigate = useNavigate();
  const { currentUser, logout = async () => {}, deleteAccount = async () => {} } = useAuth();
  const [settings, setSettings] = useState(() => readThemeSettings(currentUser?.id));
  const [profile, setProfile] = useState(EMPTY_PROFILE);
  const [step, setStep] = useState(1);
  const [profileSaved, setProfileSaved] = useState(false);

  const [errorMessage, setErrorMessage] = useState('');
  const [showScoreInfo, setShowScoreInfo] = useState(false);

  useEffect(() => {
    setSettings(readThemeSettings(currentUser?.id));
  }, [currentUser?.id]);

  const updateSetting = (key, value) => {
    const next = { ...settings, [key]: value };
    setSettings(next);
    saveThemeSettings(currentUser?.id, next);
    if (key === 'darkMode') {
      applyTheme(Boolean(value));
    }
    toast.success('Settings saved.');
  };

  const signOut = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  const removeAccount = async () => {
    if (!window.confirm('Delete your account permanently? This cannot be undone.')) return;
    if (!currentUser?.hasPassword) {
      toast.error('This account has no password. Use Forgot password to create one, then sign in and delete it.');
      return;
    }
    const password = currentUser?.hasPassword
      ? window.prompt('Enter your current password to confirm account deletion.')
      : null;
    if (currentUser?.hasPassword && !password) return;
    try {
      await deleteAccount(password);
      navigate('/login', { replace: true });
    } catch (deleteError) {
      toast.error(deleteError.message || 'Unable to delete account.');
    }
  };



  useEffect(() => {
    try {
      localStorage.removeItem('careerRecommendationHistory');
    } catch {}

    let cancelled = false;
    async function loadProfileData() {
      if (!currentUser?.id) return;

      // Purge any stale/leaked test profile data (e.g. benat) from localStorage if current user is different
      try {
        Object.keys(localStorage).forEach((k) => {
          if (k.startsWith('career-guide-profile-')) {
            const raw = localStorage.getItem(k);
            if (raw && raw.toLowerCase().includes('benat') && (!currentUser.email || !currentUser.email.toLowerCase().includes('benat'))) {
              localStorage.removeItem(k);
            }
          }
        });
      } catch {}

      let localProfile = readLocalProfile(currentUser.id);

      // Discard localProfile if it belongs to a different or missing email
      if (
        localProfile &&
        (!localProfile.email ||
          (currentUser.email &&
            localProfile.email.trim().toLowerCase() !== currentUser.email.trim().toLowerCase()))
      ) {
        localProfile = null;
        try {
          localStorage.removeItem(profileStorageKey(currentUser.id));
        } catch {}
      }

      if (
        localProfile &&
        Object.keys(localProfile).length > 0 &&
        localProfile.email &&
        currentUser.email &&
        localProfile.email.trim().toLowerCase() === currentUser.email.trim().toLowerCase()
      ) {
        setProfile({
          ...EMPTY_PROFILE,
          ...localProfile,
          fullName: currentUser.name || localProfile.fullName || '',
          email: currentUser.email || localProfile.email || '',
          entryTest: localProfile.entryTest || 'None',
        });
      } else {
        setProfile({
          ...EMPTY_PROFILE,
          fullName: currentUser.name || '',
          email: currentUser.email || '',
        });
      }

      try {
        let [{ data: savedProfile, error: profileError }] = await Promise.all([
          supabase.from('profiles').select('id, full_name, email, phone, city, academic_level, school, marks, intermediate_marks, intermediate_group, entry_test, entry_test_score, preferred_field, interests, notes, updated_at').eq('id', currentUser.id).maybeSingle(),
        ]);
        if (profileError && /column|schema cache|does not exist/i.test(profileError.message || '')) {
          const legacyResult = await supabase.from('profiles').select('id, full_name, email, academic_level, school, marks, preferred_field, interests, notes, updated_at').eq('id', currentUser.id).maybeSingle();
          savedProfile = legacyResult.data;
        }
        if (cancelled) return;

        if (savedProfile) {
          // If both emails are present, ensure they match to prevent cross-account leak
          if (
            savedProfile.email &&
            currentUser.email &&
            savedProfile.email.trim().toLowerCase() !== currentUser.email.trim().toLowerCase()
          ) {
            return;
          }

          const resolvedProfile = {
            fullName: currentUser.name || savedProfile.full_name || '',
            email: currentUser.email || savedProfile.email || '',
            phone: savedProfile.phone || '',
            city: savedProfile.city || '',
            school: savedProfile.school || '',
            marks: savedProfile.marks !== null && savedProfile.marks !== undefined ? String(savedProfile.marks) : '',
            intermediateMarks: savedProfile.intermediate_marks !== null && savedProfile.intermediate_marks !== undefined ? String(savedProfile.intermediate_marks) : '',
            intermediateGroup: savedProfile.intermediate_group || '',
            entryTest: savedProfile.entry_test || 'None',
            entryTestScore: savedProfile.entry_test_score ? String(savedProfile.entry_test_score) : '',
            academicLevel: 'Intermediate',
            preferredField: savedProfile.preferred_field || 'Technology',
            interests: savedProfile.interests || '',
            notes: savedProfile.notes || '',
          };
          setProfile((prev) => ({
            ...prev,
            ...resolvedProfile,
          }));
          saveUserProfile(currentUser.id, resolvedProfile);
        }
      } catch {
        // Local profile remains primary fallback
      }
    }
    loadProfileData();
    return () => { cancelled = true; };
  }, [currentUser?.id, currentUser?.email]);

  const completion = useMemo(() => {
    return getProfileCompletion(profile);
  }, [profile]);

  const handleChange = (event) => {
    const { name, value, type } = event.target;
    let nextValue = type === 'number' && value !== '' && Number(value) < 0 ? '0' : value;

    if (name === 'phone') {
      // Remove any characters that aren't digits, +, or spaces
      nextValue = value.replace(/[^\d+ -]/g, '');
    }

    setProfile((previous) => ({
      ...previous,
      [name]: nextValue,
      ...(name === 'entryTest' && value === 'None' ? { entryTestScore: '' } : {}),
    }));
    setProfileSaved(false);
  };

  const validateStep = (stepNumber) => {
    const hasMissing = REQUIRED_FIELDS[stepNumber].some((key) => !String(profile[key] || '').trim());
    if (hasMissing) {
      const msg = 'Please fill in all required fields before continuing.';
      setErrorMessage(msg);
      toast.error(msg);
      return false;
    }

    if (stepNumber === 1) {
      const nameError = validateFullName(profile.fullName);
      if (nameError) {
        setErrorMessage(nameError);
        toast.error(nameError);
        return false;
      }
      const cleanPhone = profile.phone.replace(/[\s-]/g, '');
      if (!/^(?:\+92|0)?3\d{9}$/.test(cleanPhone)) {
        const msg = 'Please enter a valid Pakistani mobile number (e.g., 03001234567 or +923001234567).';
        setErrorMessage(msg);
        toast.error(msg);
        return false;
      }
    }

    if (stepNumber === 2) {
      if (['marks', 'intermediateMarks'].some((key) => Number(profile[key]) < 0 || Number(profile[key]) > 100)) {
        const msg = 'Academic percentages must be between 0 and 100.';
        setErrorMessage(msg);
        toast.error(msg);
        return false;
      }
      if (profile.entryTest && profile.entryTest !== 'None' && (!String(profile.entryTestScore).trim() || Number(profile.entryTestScore) < 0 || Number(profile.entryTestScore) > 100)) {
        const msg = 'Enter an entry test score between 0 and 100, or choose "None" if you have not taken a test.';
        setErrorMessage(msg);
        toast.error(msg);
        return false;
      }
    }

    setErrorMessage('');
    return true;
  };

  const goToStep2 = () => {
    if (validateStep(1)) {
      setStep(2);
    }
  };

  const handleSave = async (event) => {
    event.preventDefault();
    if (!validateStep(1)) {
      setStep(1);
      return;
    }
    if (!validateStep(2)) {
      return;
    }

    // Save locally first to guarantee persistence
    saveUserProfile(currentUser.id, profile);
    localStorage.setItem(profileStorageKey(currentUser.id), JSON.stringify(profile));

    setProfileSaved(true);
    toast.success('Profile saved successfully! Your details are ready across all modules.');

    // Online cloud sync to Supabase (ensuring no NULL values violate table schema)
    try {
      const profilePayload = {
        id: currentUser.id,
        full_name: String(profile.fullName || currentUser.name || '').trim(),
        email: String(profile.email || currentUser.email || '').trim(),
        phone: String(profile.phone || '').trim(),
        city: String(profile.city || '').trim(),
        school: String(profile.school || '').trim(),
        marks: String(profile.marks !== null && profile.marks !== undefined ? profile.marks : '').trim(),
        intermediate_marks: String(profile.intermediateMarks !== null && profile.intermediateMarks !== undefined ? profile.intermediateMarks : '').trim(),
        intermediate_group: String(profile.intermediateGroup || ''),
        entry_test: String(profile.entryTest || 'None'),
        entry_test_score: String(profile.entryTest !== 'None' && profile.entryTestScore ? profile.entryTestScore : '').trim(),
        academic_level: String(profile.academicLevel || 'Intermediate'),
        preferred_field: String(profile.preferredField || 'Technology'),
        interests: String(profile.interests || '').trim(),
        notes: String(profile.notes || '').trim(),
        updated_at: new Date().toISOString(),
      };
      const { error: syncError } = await supabase.from('profiles').upsert(profilePayload, { onConflict: 'id' });
      if (syncError) {
        console.warn('Supabase profile sync warning:', syncError);
      }
    } catch (syncErr) {
      console.warn('Supabase profile sync failed:', syncErr);
    }
  };

  const field = (label, name, type = 'text', placeholder = '', required = false) => (
    <label className="profile-field" htmlFor={`profile-${name}`}>
      <span>{label}{required && <span className="profile-required">*</span>}</span>
      <input
        id={`profile-${name}`}
        name={name}
        type={type}
        value={profile[name]}
        onChange={handleChange}
        placeholder={placeholder}
        required={required}
        {...(type === 'number' ? { min: 0, max: 100 } : {})}
      />
    </label>
  );

  return (
    <div className="profile-page">

      {showScoreInfo && (
        <div className="profile-modal-overlay" onClick={() => setShowScoreInfo(false)}>
          <div className="profile-modal-card" onClick={(e) => e.stopPropagation()}>
            <h3>Entry Test Score Information</h3>
            <p><strong>Have you taken an entry test?</strong></p>
            <ul>
              <li><strong>Yes (ECAT, MDCAT, NET):</strong> Select your test from the dropdown and enter your percentage score (0-100).</li>
              <li><strong>No (Not taken yet):</strong> Select <strong>"None"</strong> in the Entry Test dropdown. The score field will be disabled and marked not applicable.</li>
            </ul>
            <p>Students selecting "None" achieve 100% profile completion without needing to enter 0 or placeholder scores.</p>
            <button type="button" className="profile-modal-close-btn" onClick={() => setShowScoreInfo(false)}>Got it</button>
          </div>
        </div>
      )}

      <div className="page-container profile-workspace">
        <p className="profile-eyebrow profile-page-label">Profile management</p>
        <header className="profile-topbar">
          <div className="profile-identity">
            <div className="profile-avatar">{(profile.fullName || 'S').charAt(0).toUpperCase()}</div>
            <div>
              <h1>{profile.fullName || 'Student name'}</h1>
              <p>Class of 2026 · {profile.city || 'City not set'}</p>
            </div>
          </div>
          <div className="profile-completion">
            <div
              className="profile-ring"
              role="progressbar"
              aria-valuenow={completion}
              aria-valuemin="0"
              aria-valuemax="100"
              aria-label="Profile completion progress"
            >
              <svg width="48" height="48" viewBox="0 0 48 48">
                <circle
                  cx="24"
                  cy="24"
                  r="19"
                  className="profile-ring__track"
                />
                <circle
                  cx="24"
                  cy="24"
                  r="19"
                  className="profile-ring__indicator"
                  style={{
                    strokeDasharray: 119.38,
                    strokeDashoffset: 119.38 * (1 - Math.min(100, Math.max(0, completion)) / 100),
                  }}
                />
              </svg>
              <span className="profile-ring__text">{completion}%</span>
            </div>
            <div>
              <strong>{completion}% complete</strong>
              <small>{profile.entryTest === 'None' ? 'No entry test required' : profile.entryTestScore ? 'Entry test score added' : 'Add entry test score'}</small>
            </div>
          </div>
        </header>

        <div className="profile-step-indicator">
          <span className={step === 1 ? 'profile-step profile-step--active' : 'profile-step'}>1. Personal information</span>
          <span className={step === 2 ? 'profile-step profile-step--active' : 'profile-step'}>2. Academic record</span>
        </div>

        <div className="profile-layout">
        <div className="profile-layout__main">

        {profileSaved ? (
          <section className="profile-saved-panel" role="status">
            <strong>Profile saved successfully.</strong>
            <p>Your profile data is synchronized and ready to auto-fill the University Recommender and Scholarship Finder.</p>
            <div style={{ display: 'flex', gap: '12px', marginTop: '16px' }}>
              <button type="button" className="profile-save-button" onClick={() => setProfileSaved(false)} style={{ margin: 0, width: 'auto' }}>
                Edit profile
              </button>
              <button type="button" className="profile-back-button" onClick={() => navigate('/dashboard')} style={{ margin: 0 }}>
                Go to Dashboard
              </button>
            </div>
          </section>
        ) : (
          <form onSubmit={handleSave} className="profile-form">
            {step === 1 && (
              <section className="profile-panel">
                <div className="profile-panel__heading">
                  <span className="profile-panel__icon"><UserRound size={20} /></span>
                  <div>
                    <h2>Personal information</h2>
                    <p>Your name and contact details.</p>
                  </div>
                </div>
                <div className="profile-fields">
                  {field('Full name', 'fullName', 'text', 'Your full name', true)}
                  {field('Email', 'email', 'email', 'you@example.com', true)}
                  {field('Phone number', 'phone', 'tel', '0300 1234567', true)}
                  <label className="profile-field" htmlFor="profile-city">
                    <span>Preferred city<span className="profile-required">*</span></span>
                    <select id="profile-city" name="city" value={profile.city} onChange={handleChange} required>
                      <option value="">Select a city</option>
                      {pakistaniCities.map((city) => <option key={city}>{city}</option>)}
                    </select>
                  </label>
                  {field('School / College', 'school', 'text', 'Your school or college', true)}
                </div>
                <button type="button" className="profile-save-button" onClick={goToStep2}>Next</button>
              </section>
            )}

            {step === 2 && (
              <section className="profile-panel">
                <div className="profile-panel__heading">
                  <span className="profile-panel__icon"><GraduationCap size={20} /></span>
                  <div>
                    <h2>Academic record</h2>
                    <p>Used to match your merit against university criteria.</p>
                  </div>
                </div>
                <div className="profile-fields profile-fields--academic">
                  {field('Matric %', 'marks', 'number', '88', true)}
                  {field('Intermediate %', 'intermediateMarks', 'number', '82', true)}
                  <label className="profile-field" htmlFor="profile-academicLevel">
                    <span>Academic level</span>
                    <select id="profile-academicLevel" name="academicLevel" value={profile.academicLevel} onChange={handleChange}>
                      <option>Intermediate</option>
                    </select>
                  </label>
                  <label className="profile-field" htmlFor="profile-intermediateGroup">
                    <span>Intermediate group</span>
                    <select id="profile-intermediateGroup" name="intermediateGroup" value={profile.intermediateGroup} onChange={handleChange}>
                      <option value="">Select your group</option>
                      <option>Pre-Engineering</option>
                      <option>Pre-Medical</option>
                      <option>ICS</option>
                      <option>Commerce</option>
                      <option>Arts</option>
                    </select>
                  </label>
                  <label className="profile-field" htmlFor="profile-entryTest">
                    <span>Entry test</span>
                    <select id="profile-entryTest" name="entryTest" value={profile.entryTest} onChange={handleChange}>
                      <option value="None">None (Not taken)</option>
                      <option value="ECAT">ECAT</option>
                      <option value="MDCAT">MDCAT</option>
                      <option value="NET">NET</option>
                    </select>
                  </label>
                  <label className="profile-field" htmlFor="profile-entryTestScore">
                    <span>
                      Entry test score
                      <button
                        type="button"
                        className="profile-info-button"
                        onClick={() => setShowScoreInfo(true)}
                        aria-label="Entry test score information"
                        title="Click for score info"
                      >
                        i
                      </button>
                      {profile.entryTest !== 'None' && <span className="profile-required">*</span>}
                    </span>
                    <input
                      id="profile-entryTestScore"
                      name="entryTestScore"
                      type="number"
                      min="0"
                      max="100"
                      value={profile.entryTestScore}
                      onChange={handleChange}
                      placeholder={profile.entryTest === 'None' ? 'Not applicable' : '0-100'}
                      disabled={profile.entryTest === 'None'}
                    />
                  </label>
                  <label className="profile-field profile-field--wide" htmlFor="profile-interests">
                    <span>What describes you best?</span>
                    <small>Pick the statement closest to your interests.</small>
                    <select id="profile-interests" name="interests" value={profile.interests} onChange={handleChange}>
                      <option value="">-- Select a statement --</option>
                      {interestStatements.map((statement) => <option value={statement} key={statement}>{statement}</option>)}
                    </select>
                  </label>
                </div>
                <div className="profile-button-row">
                  <button type="button" className="profile-back-button" onClick={() => setStep(1)}>Back</button>
                  <button type="submit" className="profile-save-button">Save changes</button>
                </div>
              </section>
            )}
          </form>
        )}
        {errorMessage && <p className="profile-feedback profile-feedback--error">{errorMessage}</p>}
        </div>

        <aside className="profile-layout__side" aria-label="Settings">
        {/* ========================================================
            DISPLAY SETTINGS
        ======================================================== */}
        <section className="profile-settings-section">
          <div className="profile-panel__heading">
            <span className="profile-panel__icon"><Sun size={20} /></span>
            <div>
              <h2>Display</h2>
              <p>Choose the visual style that feels right to you.</p>
            </div>
          </div>
          <label className="profile-toggle-row">
            <div className="profile-toggle-copy">
              <strong>Dark mode</strong>
              <small>Use a darker color palette across the app.</small>
            </div>
            <div className="profile-toggle-switch">
              <input
                type="checkbox"
                checked={Boolean(settings.darkMode)}
                onChange={(e) => updateSetting('darkMode', e.target.checked)}
                className="profile-toggle-input"
              />
              <span className="profile-toggle-track" aria-hidden="true" />
            </div>
          </label>
        </section>

        {/* ========================================================
            ACCOUNT MANAGEMENT
        ======================================================== */}
        <section className="profile-settings-section">
          <div className="profile-panel__heading">
            <span className="profile-panel__icon"><ShieldCheck size={20} /></span>
            <div>
              <h2>Account</h2>
              <p>Manage access to {currentUser?.email || 'your account'}.</p>
            </div>
          </div>
          <div className="profile-account-rows">
            <button
              type="button"
              className="profile-account-row"
              onClick={() => navigate('/change-password')}
            >
              <span>{currentUser?.hasPassword ? 'Change password' : 'Set a password'}</span>
              <span aria-hidden="true">›</span>
            </button>
            <button
              type="button"
              className="profile-account-row"
              onClick={signOut}
            >
              <span>Sign out</span>
              <span aria-hidden="true">›</span>
            </button>
            {!currentUser?.isAdmin && (
              <button
                type="button"
                className="profile-account-row profile-account-row--danger"
                onClick={removeAccount}
              >
                <span>Delete account</span>
                <span aria-hidden="true">›</span>
              </button>
            )}
          </div>
        </section>
        </aside>
        </div>
      </div>
    </div>
  );
}

export default Profile;
