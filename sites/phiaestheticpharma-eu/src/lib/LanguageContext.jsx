import React, { createContext, useContext, useState } from 'react';

const LanguageContext = createContext();

const translations = {
  nav: {
    home: { es: 'Inicio', en: 'Home' },
    courses: { es: 'Cursos', en: 'Courses' },
    methodology: { es: 'Metodología', en: 'Methodology' },
    team: { es: 'Equipo', en: 'Team' },
    certifications: { es: 'Certificaciones', en: 'Certifications' },
    calendar: { es: 'Calendario', en: 'Calendar' },
    contact: { es: 'Contacto', en: 'Contact' },
    blog: { es: 'Blog', en: 'Blog' },
  },
  home: {
    heroTag: { es: 'Exclusivo para Médicos y Odontólogos', en: 'Exclusive for Physicians & Dentists' },
    heroTitle: {
      es: 'Formación Clínica de Élite en Medicina Estética',
      en: 'Elite Clinical Training in Aesthetic Medicine',
    },
    heroSubtitle: {
      es: 'Programa de formación avanzada diseñado exclusivamente para médicos y odontólogos colegiados. Eleva tu práctica clínica con los más altos estándares científicos.',
      en: 'Advanced training program designed exclusively for licensed physicians and dentists. Elevate your clinical practice with the highest scientific standards.',
    },
    heroBadge: { es: 'Acceso restringido a profesionales sanitarios colegiados', en: 'Access restricted to licensed healthcare professionals' },
    heroCta: { es: 'Descubre Nuestros Cursos', en: 'Discover Our Courses' },
    heroCtaSecondary: { es: 'Conoce Nuestra Metodología', en: 'Learn Our Methodology' },
    aboutTitle: { es: 'Formación para Profesionales de la Salud', en: 'Training for Healthcare Professionals' },
    aboutText: {
      es: 'PHI Aesthetic Pharma es la academia de referencia para médicos y odontólogos en formación de medicina estética avanzada. Nuestros programas, basados en evidencia clínica y validados científicamente, están exclusivamente dirigidos a profesionales con título habilitante y número de colegiado vigente.',
      en: 'PHI Aesthetic Pharma is the reference academy for physicians and dentists in advanced aesthetic medicine training. Our programs, based on clinical evidence and scientifically validated, are exclusively directed at licensed professionals with a valid registration number.',
    },
    statsStudents: { es: 'Médicos y Odontólogos Formados', en: 'Physicians & Dentists Trained' },
    statsCourses: { es: 'Programas Clínicos', en: 'Clinical Programs' },
    statsCountries: { es: 'Países', en: 'Countries' },
    statsYears: { es: 'Años de Experiencia Clínica', en: 'Years of Clinical Experience' },
    whyTitle: { es: '¿Por Qué PHI para Tu Práctica Clínica?', en: 'Why PHI for Your Clinical Practice?' },
    why1Title: { es: 'Evidencia Clínica y Científica', en: 'Clinical & Scientific Evidence' },
    why1Text: { es: 'Todos nuestros protocolos están respaldados por investigación científica peer-reviewed y validación clínica independiente.', en: 'All our protocols are backed by peer-reviewed scientific research and independent clinical validation.' },
    why2Title: { es: 'Práctica Clínica Supervisada', en: 'Supervised Clinical Practice' },
    why2Text: { es: 'Sesiones prácticas con pacientes reales bajo la supervisión directa de médicos especialistas certificados.', en: 'Hands-on sessions with real patients under the direct supervision of certified specialist physicians.' },
    why3Title: { es: 'Certificación con Aval Médico', en: 'Medically Endorsed Certification' },
    why3Text: { es: 'Certificaciones con reconocimiento internacional para profesionales sanitarios colegiados.', en: 'Internationally recognized certifications for licensed healthcare professionals.' },
    ctaTitle: { es: 'Acceso Exclusivo para Médicos y Odontólogos', en: 'Exclusive Access for Physicians & Dentists' },
    ctaText: { es: 'Solicita información con tu número de colegiado y únete a la comunidad de profesionales sanitarios que lideran la medicina estética en Europa.', en: 'Request information with your registration number and join the community of healthcare professionals leading aesthetic medicine in Europe.' },
    ctaButton: { es: 'Solicitar Información', en: 'Request Information' },
  },
  courses: {
    title: { es: 'Nuestros Cursos', en: 'Our Courses' },
    subtitle: { es: 'Programas diseñados para profesionales que buscan la excelencia en medicina estética.', en: 'Programs designed for professionals seeking excellence in aesthetic medicine.' },
    duration: { es: 'Duración', en: 'Duration' },
    level: { es: 'Nivel', en: 'Level' },
    moreInfo: { es: 'Más Información', en: 'More Information' },
    beginner: { es: 'Principiante', en: 'Beginner' },
    intermediate: { es: 'Intermedio', en: 'Intermediate' },
    advanced: { es: 'Avanzado', en: 'Advanced' },
    expert: { es: 'Experto', en: 'Expert' },
  },
  methodology: {
    title: { es: 'Nuestra Metodología', en: 'Our Methodology' },
    subtitle: { es: 'Un enfoque integral que combina teoría, práctica y seguimiento continuo.', en: 'A comprehensive approach that combines theory, practice, and continuous follow-up.' },
    step1Title: { es: 'Fundamentos Teóricos', en: 'Theoretical Foundations' },
    step1Text: { es: 'Base científica sólida con las últimas investigaciones y protocolos actualizados.', en: 'Solid scientific base with the latest research and updated protocols.' },
    step2Title: { es: 'Demostración Clínica', en: 'Clinical Demonstration' },
    step2Text: { es: 'Observación directa de procedimientos realizados por expertos internacionales.', en: 'Direct observation of procedures performed by international experts.' },
    step3Title: { es: 'Práctica Supervisada', en: 'Supervised Practice' },
    step3Text: { es: 'Ejecución de procedimientos con pacientes reales bajo supervisión directa.', en: 'Execution of procedures with real patients under direct supervision.' },
    step4Title: { es: 'Evaluación y Certificación', en: 'Assessment & Certification' },
    step4Text: { es: 'Evaluación rigurosa de competencias y otorgamiento de certificación oficial.', en: 'Rigorous competency assessment and official certification granting.' },
    philosophyTitle: { es: 'Filosofía PHI', en: 'PHI Philosophy' },
    philosophyText: { es: 'Creemos que la excelencia en medicina estética nace de la intersección entre el conocimiento científico profundo, la habilidad técnica refinada y una sensibilidad artística innata. Cada profesional que forma parte de nuestra comunidad se compromete con estos tres pilares.', en: 'We believe excellence in aesthetic medicine is born at the intersection of deep scientific knowledge, refined technical skill, and innate artistic sensibility. Every professional in our community commits to these three pillars.' },
  },
  team: {
    title: { es: 'Nuestro Equipo', en: 'Our Team' },
    subtitle: { es: 'Profesionales de referencia internacional en medicina estética.', en: 'International reference professionals in aesthetic medicine.' },
  },
  certifications: {
    title: { es: 'Certificaciones', en: 'Certifications' },
    subtitle: { es: 'Avala tu expertise con certificaciones reconocidas internacionalmente.', en: 'Validate your expertise with internationally recognized certifications.' },
    requirements: { es: 'Requisitos', en: 'Requirements' },
    benefits: { es: 'Beneficios', en: 'Benefits' },
  },
  calendar: {
    title: { es: 'Calendario de Formación', en: 'Training Calendar' },
    subtitle: { es: 'Próximas fechas de nuestros programas formativos.', en: 'Upcoming dates for our training programs.' },
    location: { es: 'Ubicación', en: 'Location' },
    spots: { es: 'Plazas disponibles', en: 'Available spots' },
    register: { es: 'Inscribirme', en: 'Register' },
  },
  contact: {
    title: { es: 'Contacto Profesional', en: 'Professional Contact' },
    subtitle: { es: 'Área reservada a médicos y odontólogos colegiados. Incluye tu número de colegiado para que podamos verificar tu titulación y darte acceso a nuestros programas.', en: 'Area reserved for licensed physicians and dentists. Include your registration number so we can verify your credentials and grant you access to our programs.' },
    name: { es: 'Nombre completo', en: 'Full name' },
    email: { es: 'Correo electrónico', en: 'Email address' },
    phone: { es: 'Teléfono', en: 'Phone' },
    collegiate: { es: 'Nº de Colegiado', en: 'Registration Number' },
    collegiatePlaceholder: { es: 'Ej: 280123456 (médico) / 28-00123 (odontólogo)', en: 'E.g.: 280123456 (physician) / 28-00123 (dentist)' },
    subject: { es: 'Asunto', en: 'Subject' },
    message: { es: 'Mensaje', en: 'Message' },
    send: { es: 'Enviar Solicitud', en: 'Send Request' },
    address: { es: 'Dirección', en: 'Address' },
    schedule: { es: 'Horario', en: 'Schedule' },
    scheduleText: { es: 'Lun - Vie: 9:00 - 18:00', en: 'Mon - Fri: 9:00 AM - 6:00 PM' },
    collegiateNote: { es: '* Acceso exclusivo para profesionales sanitarios colegiados (médicos y odontólogos).', en: '* Exclusive access for licensed healthcare professionals (physicians and dentists).' },
  },
  blog: {
    title: { es: 'Blog', en: 'Blog' },
    subtitle: { es: 'Artículos, investigaciones y novedades en medicina estética.', en: 'Articles, research, and news in aesthetic medicine.' },
    readMore: { es: 'Leer Más', en: 'Read More' },
    allCategories: { es: 'Todas', en: 'All' },
    minRead: { es: 'min de lectura', en: 'min read' },
  },
  footer: {
    tagline: { es: 'Excelencia en formación de medicina estética', en: 'Excellence in aesthetic medicine training' },
    quickLinks: { es: 'Enlaces Rápidos', en: 'Quick Links' },
    contactInfo: { es: 'Contacto', en: 'Contact' },
    legal: { es: 'Legal', en: 'Legal' },
    privacy: { es: 'Política de Privacidad', en: 'Privacy Policy' },
    terms: { es: 'Términos y Condiciones', en: 'Terms & Conditions' },
    rights: { es: 'Todos los derechos reservados.', en: 'All rights reserved.' },
  },
};

export function LanguageProvider({ children }) {
  const [lang, setLang] = useState('es');
  const t = (section, key) => translations[section]?.[key]?.[lang] || key;
  const toggleLang = () => setLang(prev => (prev === 'es' ? 'en' : 'es'));
  return (
    <LanguageContext.Provider value={{ lang, setLang, toggleLang, t }}>
      {children}
    </LanguageContext.Provider>
  );
}

export function useLang() {
  return useContext(LanguageContext);
}