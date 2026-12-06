import React from 'react';
import { motion } from 'framer-motion';
import { useLang } from '@/lib/LanguageContext';
import { GraduationCap, BookOpen, Globe2, Award } from 'lucide-react';

const stats = [
  { key: 'statsStudents', value: '2,500+', icon: GraduationCap },
  { key: 'statsCourses', value: '24', icon: BookOpen },
  { key: 'statsCountries', value: '18', icon: Globe2 },
  { key: 'statsYears', value: '12+', icon: Award },
];

export default function StatsSection() {
  const { t } = useLang();

  return (
    <motion.div
      initial={{ opacity: 0, x: 30 }}
      whileInView={{ opacity: 1, x: 0 }}
      viewport={{ once: true }}
      transition={{ duration: 0.7 }}
      className="grid grid-cols-2 gap-6"
    >
      {stats.map((stat, i) => {
        const Icon = stat.icon;
        return (
          <motion.div
            key={stat.key}
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.5, delay: i * 0.1 }}
            className="bg-card border border-border rounded-2xl p-6 text-center hover:shadow-lg transition-shadow duration-300"
          >
            <Icon className="w-6 h-6 text-primary mx-auto mb-3" />
            <div className="font-display text-2xl sm:text-3xl font-bold text-foreground">{stat.value}</div>
            <div className="font-body text-xs text-muted-foreground mt-1 uppercase tracking-wider">{t('home', stat.key)}</div>
          </motion.div>
        );
      })}
    </motion.div>
  );
}