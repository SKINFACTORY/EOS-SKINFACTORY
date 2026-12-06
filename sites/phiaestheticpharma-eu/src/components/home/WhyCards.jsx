import React from 'react';
import { motion } from 'framer-motion';
import { useLang } from '@/lib/LanguageContext';
import { FlaskConical, Eye, ShieldCheck } from 'lucide-react';

const cards = [
  { titleKey: 'why1Title', textKey: 'why1Text', icon: FlaskConical },
  { titleKey: 'why2Title', textKey: 'why2Text', icon: Eye },
  { titleKey: 'why3Title', textKey: 'why3Text', icon: ShieldCheck },
];

export default function WhyCards() {
  const { t } = useLang();

  return (
    <div className="grid md:grid-cols-3 gap-8">
      {cards.map((card, i) => {
        const Icon = card.icon;
        return (
          <motion.div
            key={i}
            initial={{ opacity: 0, y: 30 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.5, delay: i * 0.15 }}
            className="group bg-card border border-border rounded-2xl p-8 hover:shadow-xl hover:-translate-y-1 transition-all duration-300"
          >
            <div className="w-12 h-12 rounded-xl bg-primary/10 flex items-center justify-center mb-6 group-hover:bg-primary/20 transition-colors">
              <Icon className="w-6 h-6 text-primary" />
            </div>
            <h3 className="font-display text-xl font-semibold text-foreground mb-3">
              {t('home', card.titleKey)}
            </h3>
            <p className="font-body text-sm text-muted-foreground leading-relaxed">
              {t('home', card.textKey)}
            </p>
          </motion.div>
        );
      })}
    </div>
  );
}