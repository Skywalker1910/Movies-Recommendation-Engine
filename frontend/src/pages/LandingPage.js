import React from 'react';
import { Link } from 'react-router-dom';
import {
  AppWindow, ArrowRight, ArrowUpRight, BrainCircuit, ChartNoAxesColumn, Clapperboard, Cloud,
  CodeXml, Database, Heart, Layers, ListOrdered, LogIn, Play, Server, ShieldCheck,
  SlidersHorizontal, Sparkles, Star, Users, Workflow,
} from 'lucide-react';
import Brand from '../components/Brand';
import PublicHeader from '../components/PublicHeader';
import { Card, Stat } from '../components/ui';
// Written by scripts/train_hybrid.py, so the page cannot drift from the results.
import results from '../content/modelResults.json';

const REPO = 'https://github.com/Skywalker1910/Movies-Recommendation-Engine';
const DOCS = `${REPO}/blob/main/documents`;

const STATS = [
  { value: '26M', label: 'ratings studied', icon: Star, tone: 'gold' },
  { value: '270K', label: 'MovieLens users', icon: Users, tone: 'teal' },
  { value: '45K', label: 'films in the catalog', icon: Clapperboard, tone: 'blue' },
  { value: '13K', label: 'films the hybrid ranks', icon: Sparkles, tone: 'purple' },
];

const PIPELINE = [
  { icon: Heart, tone: 'red', title: 'Films you like', text: 'A few favorites are enough. No rating history needed.' },
  { icon: BrainCircuit, tone: 'purple', title: 'EASE + Mult-VAE', text: 'A linear model and a neural network each score every film.' },
  { icon: SlidersHorizontal, tone: 'orange', title: 'Your preferences', text: 'Recent popularity, chosen genres and languages adjust the order.' },
  { icon: ListOrdered, tone: 'green', title: 'Your list', text: 'Each pick can say which of your films led to it.' },
];

const UNDER_THE_HOOD = [
  {
    icon: Database, tone: 'teal', label: 'Dataset', title: 'MovieLens ratings and film metadata',
    points: [
      '26,024,289 ratings from 270,896 users, up to August 2017',
      '45,433 films with genres, overviews, cast, crew and keywords',
      'Split by time, so models are tested on what came later',
    ],
    links: [
      { text: 'Data exploration', href: `${DOCS}/data_science/01_eda_movielens.md` },
      { text: 'Preprocessing', href: `${DOCS}/data_science/04_preprocessing.md` },
    ],
  },
  {
    icon: Layers, tone: 'gold', label: 'Machine learning', title: 'From a baseline to an item model',
    points: [
      'Bayesian popularity: the baseline and cold-start fallback',
      'TF-IDF similarity: related films from their text',
      'FunkSVD matrix factorisation: predicts ratings',
      'EASE: learns which films are liked together',
    ],
    links: [
      { text: 'Content model', href: `${DOCS}/data_science/05_content_based.md` },
      { text: 'Matrix factorisation', href: `${DOCS}/data_science/07_matrix_factorization.md` },
    ],
  },
  {
    icon: BrainCircuit, tone: 'purple', label: 'Neural models', title: 'A network that works for new users',
    points: [
      'Mult-VAE, a variational autoencoder, reads any list of liked films',
      'Trained with PyTorch and served with NumPy, to fit a small server',
      'NeuMF was built and measured first, then replaced: it only worked for users seen in training',
    ],
    links: [
      { text: 'NeuMF study', href: `${DOCS}/data_science/08_neural_network.md` },
      { text: 'Training script', href: `${REPO}/blob/main/scripts/train_hybrid.py` },
    ],
  },
];

const ENGINEERING = [
  [AppWindow, 'blue', 'Web app', 'React single-page app with a preview that needs no account'],
  [Server, 'teal', 'API', 'Flask REST service, JWT sign-in and a separate admin console'],
  [ShieldCheck, 'green', 'Protection', 'Rate limits, input validation and request size caps'],
  [Workflow, 'purple', 'Delivery', 'Tests and a container start check in GitHub Actions, deploy on merge'],
  [Cloud, 'orange', 'Hosting', 'Docker Compose and nginx on AWS EC2, HTTPS with automatic renewal'],
];

const CHART = [
  ['popular, all time', 'Most popular films'],
  ['popular since 2014', 'Popular since 2014'],
  ['EASE + recency', 'EASE + recency'],
  ['EASE + Mult-VAE + recency', 'Hybrid: EASE + Mult-VAE + recency'],
];

function Results() {
  const rows = CHART.map(([key, label]) => ({ label, score: results.models[key]['ndcg@10'][0] }));
  const best = Math.max(...rows.map(row => row.score));
  return (
    <Card title="How well the lists rank what people liked next" icon={ChartNoAxesColumn} className="results">
      <figure>
        <ul>
          {rows.map((row, index) => (
            <li key={row.label} className={index === rows.length - 1 ? 'best' : ''}>
              <span>{row.label}</span>
              <span className="meter" aria-hidden="true"><span style={{ width: `${(row.score / best) * 100}%` }} /></span>
              <strong>{row.score.toFixed(3)}</strong>
            </li>
          ))}
        </ul>
        <figcaption className="note-sm">
          NDCG@10, higher is better. Offline test on {results.reportUsers.toLocaleString('en-US')} held-out
          users who each show 5 liked films. It is not a live A/B test, and the neural model adds
          only a little over EASE.
        </figcaption>
      </figure>
    </Card>
  );
}

function SourceLinks({ links }) {
  return (
    <div className="source-links">
      {links.map(link => (
        <a key={link.href} href={link.href} target="_blank" rel="noopener noreferrer">
          {link.text} <ArrowUpRight size={14} />
        </a>
      ))}
    </div>
  );
}

function Section({ id, label, title, children }) {
  return (
    <section id={id} className="landing-section">
      <p className="eyebrow">{label}</p>
      <h2>{title}</h2>
      {children}
    </section>
  );
}

export default function LandingPage() {
  return (
    <div data-theme="public">
      <PublicHeader>
        <nav aria-label="Landing page navigation">
          <a href="#how-it-works">How it works</a>
          <a href="#under-the-hood">Under the hood</a>
          <a href="#engineering">Engineering</a>
          <a href={REPO} target="_blank" rel="noopener noreferrer">GitHub</a>
        </nav>
      </PublicHeader>

      <main className="landing page-enter">
        <section className="landing-hero">
          <span className="pill"><CodeXml size={13} /> A machine learning and software engineering portfolio project</span>
          <h1>Find your next <span>favorite film.</span></h1>
          <p className="landing-sub">
            Tell us a few films you love and get recommendations in seconds, from a hybrid of
            classic machine learning and a neural network.
          </p>
          <div className="landing-cta">
            <Link to="/register" className="btn btn-primary btn-lg">Create your profile <ArrowRight size={18} /></Link>
            <Link to="/preview" className="btn btn-secondary btn-lg"><Play size={17} /> Try the preview</Link>
            <Link to="/login" className="btn btn-ghost btn-lg"><LogIn size={17} /> Sign in to your account</Link>
          </div>
          <p className="note-sm">The preview works without an account.</p>
          <dl className="stats">{STATS.map(stat => <Stat key={stat.label} {...stat} />)}</dl>
        </section>

        <Section id="how-it-works" label="How it works" title="From a few favorites to a ranked list">
          <ol className="pipeline">
            {PIPELINE.map(({ icon: Icon, tone, title, text }, index) => (
              <li key={title} className="panel panel-body">
                <div><Icon size={24} strokeWidth={1.8} className={`tone-${tone}`} /><span>{index + 1}</span></div>
                <strong>{title}</strong>
                <p className="note">{text}</p>
              </li>
            ))}
          </ol>
        </Section>

        <Section id="under-the-hood" label="Under the hood" title="The data and the models">
          <div className="models">
            {UNDER_THE_HOOD.map(({ icon: Icon, tone, label, title, points, links }) => (
              <article key={label} className="panel panel-body">
                <p className={`model-kind tone-${tone}`}><Icon size={18} /> {label}</p>
                <h3>{title}</h3>
                <ul className="bullets note">{points.map(point => <li key={point}>{point}</li>)}</ul>
                <SourceLinks links={links} />
              </article>
            ))}
          </div>
          <Results />
        </Section>

        <Section id="engineering" label="Engineering" title="Built to run, not only to train">
          <dl className="panel engineering">
            {ENGINEERING.map(([Icon, tone, term, detail]) => (
              <div key={term}><dt><Icon size={18} className={`tone-${tone}`} /> {term}</dt><dd className="note">{detail}</dd></div>
            ))}
          </dl>
          <SourceLinks links={[
            { text: 'System architecture', href: `${DOCS}/architecture/system_architecture.md` },
            { text: 'Source code', href: REPO },
          ]} />
        </Section>

        <section className="landing-end">
          <h2>Your next great watch starts with a few favorites.</h2>
          <div className="landing-cta">
            <Link to="/preview" className="btn btn-secondary btn-lg"><Play size={17} /> See it work</Link>
            <Link to="/register" className="btn btn-primary btn-lg">Get started <ArrowRight size={18} /></Link>
          </div>
        </section>
      </main>

      <footer className="landing-footer">
        <Brand />
        <span>Ratings from MovieLens (GroupLens). Film images and details from TMDB.</span>
      </footer>
    </div>
  );
}
