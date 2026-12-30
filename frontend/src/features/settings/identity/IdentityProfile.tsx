import { useState, type Dispatch, type SetStateAction } from 'react';
import { useTranslation } from 'react-i18next';
import { User, ShieldCheck, Mail, Phone, MapPin, CreditCard, FileText } from 'lucide-react';
import { FormGroup } from '../../../shared/ui/settings/SettingsPrimitives';
import { SettingsSectionTabs } from '../../../shared/ui/settings/SettingsSectionTabs';

export interface IdentityProfileData {
    readonly address?: string | null;
    readonly city?: string | null;
    readonly dni_nie?: string | null;
    readonly email?: string | null;
    readonly first_name?: string | null;
    readonly full_name?: string | null;
    readonly last_name?: string | null;
    readonly notes?: string | null;
    readonly phone?: string | null;
    readonly zip_code?: string | null;
}


type IdentityProfileField = keyof IdentityProfileData;


export interface IdentityProfileProps {
    readonly profile: IdentityProfileData;
    readonly setProfile: Dispatch<SetStateAction<IdentityProfileData>>;
    readonly setUserName: Dispatch<SetStateAction<string>>;
    readonly userName: string;
}


export default function IdentityProfile({
    userName,
    setUserName,
    profile,
    setProfile,
}: IdentityProfileProps) {
    const { t } = useTranslation();
    const [activeSection, setActiveSection] = useState('assistant');

    const handleChange = (field: IdentityProfileField, value: string): void => {
        // Functional update: using `profile` from the closure can lose changes
        // if the user types quickly into two fields and the second onChange uses
        // a snapshot before React applies the first one.
        setProfile(prev => ({ ...prev, [field]: value }));
    };

    return (
        <div className="animate-in">
            <div className="settings-section-title-wrap">
                <div className="flex items-center gap-3.5">
                    <div className="settings-section-icon-wrap"><User size={20} /></div>
                    <h2 className="settings-section-title">{t('settings.profile.title')}</h2>
                </div>
            </div>
            <p className="settings-desc">{t('settings.profile.desc')}</p>

            <SettingsSectionTabs
                ariaLabel={t('settings.profile.sections_label')}
                activeId={activeSection}
                onChange={setActiveSection}
                items={[
                    { id: 'assistant', icon: FileText, label: t('settings.profile.assistant_section') },
                    { id: 'contact', icon: ShieldCheck, label: t('settings.profile.contact_section') },
                ]}
            />

            {/* AI Assistant Config Section */}
            {activeSection === 'assistant' && <section className="settings-section" aria-label={t('settings.profile.assistant_section')}>
                <FormGroup
                    label={t('settings.profile.ai_username_label', "Username (AI)")}
                    description={t('settings.profile.ai_username_desc', "This is how the artificial intelligence agents will address you.")}
                >
                    <input
                        type="text"
                        className="gnosi-input"
                        value={userName || ''}
                        onChange={(event) => {
                            setUserName(event.target.value);
                        }}
                        placeholder={t('settings.profile.ai_username_placeholder', "e.g. Ismael")}
                    />
                </FormGroup>
            </section>}

            {/* Personal Data Section */}
            {activeSection === 'contact' && <section className="settings-section" aria-label={t('settings.profile.contact_section')}>
                <div className="grid gap-x-8 sm:grid-cols-2">
                    <FormGroup label={t('settings.profile.full_name_label', "Full Name")} description={undefined}>
                        <input
                            type="text"
                            className="gnosi-input"
                            value={profile.full_name || ''}
                            onChange={(event) => {
                                handleChange('full_name', event.target.value);
                            }}
                            placeholder={t('settings.profile.full_name_placeholder', "John Smith")}
                        />
                    </FormGroup>

                    <FormGroup label={t('settings.profile.email_label', 'Email')} description={undefined}>
                        <div style={{ position: 'relative' }}>
                            <Mail size={16} style={{ position: 'absolute', left: '16px', top: '50%', transform: 'translateY(-50%)', opacity: 0.4 }} />
                            <input
                                type="email"
                                className="gnosi-input"
                                style={{ paddingLeft: '44px' }}
                                value={profile.email || ''}
                                onChange={(event) => {
                                    handleChange('email', event.target.value);
                                }}
                                placeholder={t('settings.profile.email_placeholder', "your@email.com")}
                            />
                        </div>
                    </FormGroup>

                    <FormGroup label={t('settings.profile.first_name_label', "First Name")} description={undefined}>
                        <input
                            type="text"
                            className="gnosi-input"
                            value={profile.first_name || ''}
                            onChange={(event) => {
                                handleChange('first_name', event.target.value);
                            }}
                        />
                    </FormGroup>

                    <FormGroup label={t('settings.profile.last_name_label', "Last Name")} description={undefined}>
                        <input
                            type="text"
                            className="gnosi-input"
                            value={profile.last_name || ''}
                            onChange={(event) => {
                                handleChange('last_name', event.target.value);
                            }}
                        />
                    </FormGroup>

                    <FormGroup label={t('settings.profile.phone_label', "Phone")} description={undefined}>
                        <div style={{ position: 'relative' }}>
                            <Phone size={16} style={{ position: 'absolute', left: '16px', top: '50%', transform: 'translateY(-50%)', opacity: 0.4 }} />
                            <input
                                type="text"
                                className="gnosi-input"
                                style={{ paddingLeft: '44px' }}
                                value={profile.phone || ''}
                                onChange={(event) => {
                                    handleChange('phone', event.target.value);
                                }}
                            />
                        </div>
                    </FormGroup>

                    <FormGroup label={t('settings.profile.dni_nie_label', 'DNI / NIE')} description={undefined}>
                        <div style={{ position: 'relative' }}>
                            <CreditCard size={16} style={{ position: 'absolute', left: '16px', top: '50%', transform: 'translateY(-50%)', opacity: 0.4 }} />
                            <input
                                type="text"
                                className="gnosi-input"
                                style={{ paddingLeft: '44px' }}
                                value={profile.dni_nie || ''}
                                onChange={(event) => {
                                    handleChange('dni_nie', event.target.value);
                                }}
                            />
                        </div>
                    </FormGroup>
                </div>

                <div style={{ marginTop: '32px' }}>
                    <FormGroup label={t('settings.profile.address_label', "Address")} description={undefined}>
                        <div style={{ position: 'relative' }}>
                            <MapPin size={16} style={{ position: 'absolute', left: '16px', top: '50%', transform: 'translateY(-50%)', opacity: 0.4 }} />
                            <input
                                type="text"
                                className="gnosi-input"
                                style={{ paddingLeft: '44px' }}
                                value={profile.address || ''}
                                onChange={(event) => {
                                    handleChange('address', event.target.value);
                                }}
                                placeholder={t('settings.profile.address_placeholder', "Street, number, floor...")}
                            />
                        </div>
                    </FormGroup>
                </div>

                <div className="grid gap-x-8 sm:grid-cols-2">
                    <FormGroup label={t('settings.profile.city_label', "City")} description={undefined}>
                        <input
                            type="text"
                            className="gnosi-input"
                            value={profile.city || ''}
                            onChange={(event) => {
                                handleChange('city', event.target.value);
                            }}
                        />
                    </FormGroup>
                    <FormGroup label={t('settings.profile.zip_code_label', "Zip Code")} description={undefined}>
                        <input
                            type="text"
                            className="gnosi-input"
                            value={profile.zip_code || ''}
                            onChange={(event) => {
                                handleChange('zip_code', event.target.value);
                            }}
                        />
                    </FormGroup>
                </div>

                <div style={{ marginTop: '32px' }}>
                    <FormGroup label={t('settings.profile.notes_label', "Additional Notes")} description={undefined}>
                        <textarea
                            className="gnosi-input"
                            style={{ minHeight: '120px', resize: 'vertical', paddingTop: '14px' }}
                            value={profile.notes || ''}
                            onChange={(event) => {
                                handleChange('notes', event.target.value);
                            }}
                            placeholder={t('settings.profile.notes_placeholder', "Other useful information...")}
                        />
                    </FormGroup>
                </div>
            </section>}
        </div>
    );
}
