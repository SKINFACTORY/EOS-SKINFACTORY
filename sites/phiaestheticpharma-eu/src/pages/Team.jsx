import React from 'react';
import { useLang } from '@/lib/LanguageContext';
import { motion } from 'framer-motion';

const teamMembers = [
  {
    name: 'Dra. Neus López Canet',
    role: { es: 'Directora Médica', en: 'Medical Director' },
    bio: { es: 'Más de 16 años de experiencia en medicina estética. Especialista en armonización facial y técnicas avanzadas de rejuvenecimiento.', en: 'Over 16 years of experience in aesthetic medicine. Specialist in facial harmonization and advanced rejuvenation techniques.' },
    photo: '/img/47c111ca9_Neuskin.jpeg',
    initials: 'NL',
    specialty: { es: 'Armonización Facial', en: 'Facial Harmonization' },
  },
  {
    name: 'Dr. Javier Lima Villamil',
    role: { es: 'Director de Formación Internacional', en: 'Director of International Training' },
    bio: { es: 'Referente internacional en técnicas de inyección. Ponente habitual en congresos de medicina estética.', en: 'International reference in injection techniques. Regular speaker at aesthetic medicine congresses.' },
    photo: '/img/3384f2051_javierlimavillamil.jpg',
    initials: 'JL',
    specialty: { es: 'Técnicas de Inyección', en: 'Injection Techniques' },
  },
  {
    name: 'Dra. Carla Pitarch García',
    role: { es: 'Directora de Armonización Orofacial', en: 'Director of Orofacial Harmonization' },
    bio: { es: 'Doctora en Odontología con amplia trayectoria investigadora. Responsable del rigor científico de nuestros programas.', en: 'PhD in Dentistry with extensive research background. Responsible for the scientific rigor of our programs.' },
    photo: '/img/85ca0a879_carlapitarchgarcia-1.png',
    initials: 'CP',
    specialty: { es: 'Odontología Orofacial Internacional', en: 'International Orofacial Dentistry' },
  },
  {
    name: 'Dr. Miguel Torres',
    role: { es: 'Especialista en Anatomía', en: 'Anatomy Specialist' },
    bio: { es: 'Profesor de anatomía aplicada con enfoque en seguridad clínica y zonas de riesgo facial.', en: 'Applied anatomy professor focused on clinical safety and facial risk zones.' },
    initials: 'MT',
    specialty: { es: 'Anatomía Aplicada', en: 'Applied Anatomy' },
  },
  {
    name: 'Dra. Laura Vega',
    role: { es: 'Directora de Certificaciones', en: 'Certifications Director' },
    bio: { es: 'Experta en estándares internacionales de calidad y acreditación en medicina estética.', en: 'Expert in international quality and accreditation standards in aesthetic medicine.' },
    initials: 'LV',
    specialty: { es: 'Acreditación Internacional', en: 'International Accreditation' },
  },
  {
    name: 'Dr. Pablo Fernández',
    role: { es: 'Especialista en Innovación', en: 'Innovation Specialist' },
    bio: { es: 'Líder en la incorporación de nuevas tecnologías y técnicas vanguardistas al programa formativo.', en: 'Leader in incorporating new technologies and cutting-edge techniques into the training program.' },
    initials: 'PF',
    specialty: { es: 'Innovación Tecnológica', en: 'Tech Innovation' },
  },
];

export default function Team() {
  const { t, lang } = useLang();

  return (
    <div className="min-h-screen bg-[#F2F2F5]">
      {/* Header */}
      <div className="bg-white border-b border-[#E0E0E8] pt-28 pb-16 px-6">
        <div className="max-w-5xl mx-auto">
          <p className="font-body text-xs font-semibold tracking-widest3 uppercase text-[#8B6F9E] mb-4">— PHI Faculty —</p>
          <h1 className="font-display font-light text-[#1A2D45] mb-3" style={{ fontSize: 'clamp(2.5rem, 6vw, 4.5rem)' }}>
            {t('team', 'title')}
          </h1>
          <div className="w-12 h-0.5 bg-[#8B6F9E] mb-5" />
          <p className="font-body font-light text-[#3D5A80]/65 text-sm tracking-wide max-w-lg">
            {t('team', 'subtitle')}
          </p>
        </div>
      </div>

      {/* Grid */}
      <div className="max-w-5xl mx-auto px-6 py-20">
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-5">
          {teamMembers.map((member, i) => (
            <motion.div
              key={i}
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ duration: 0.4, delay: i * 0.08 }}
              className="group bg-white border border-[#E0E0E8] hover:border-[#3D5A80]/30 hover:shadow-lg hover:-translate-y-0.5 transition-all duration-300 overflow-hidden"
            >
              <div className="h-0.5 bg-[#3D5A80]" />
              <div className="p-7">
                <div className="flex items-center gap-3 mb-5">
                  <div className={`w-16 h-16 shrink-0 overflow-hidden flex items-center justify-center ${member.photo ? 'bg-white' : 'bg-gradient-to-br from-[#3D5A80] to-[#8B6F9E]'}`}>
                    {member.photo ? (
                      <img src={member.photo} alt={member.name} className="w-full h-full object-cover object-center" />
                    ) : (
                      <span className="font-display text-sm font-light text-white/90">{member.initials}</span>
                    )}
                  </div>
                  <div className="min-w-0">
                    <h3 className="font-display text-base font-medium text-[#1A2D45] whitespace-nowrap">{member.name}</h3>
                    <p className="font-body text-xs text-[#3D5A80] font-semibold tracking-wide mt-0.5 whitespace-nowrap">{member.role[lang]}</p>
                  </div>
                </div>

                <span className="inline-block px-2.5 py-0.5 bg-[#F2F2F5] border border-[#E0E0E8] text-xs font-body text-[#3D5A80] tracking-wide mb-4">
                  {member.specialty[lang]}
                </span>

                <p className="font-body text-xs text-[#3D5A80]/60 leading-loose font-light tracking-wide">
                  {member.bio[lang]}
                </p>
              </div>
            </motion.div>
          ))}
        </div>
      </div>
    </div>
  );
}