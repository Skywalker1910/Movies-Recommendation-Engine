import React from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight, ArrowUpRight, BrainCircuit, Database, Layers, LogIn, Play, Server,
} from 'lucide-react';
import Brand from '../components/Brand';
// Written by scripts/train_hybrid.py, so the page cannot drift from the results.
import results from '../content/modelResults.json';

const REPO = 'https://github.com/Skywalker1910/Movies-Recommendation-Engine';
const DOCS = `${REPO}/blob/main/documents`;

const STATS = [
  { value: '26M', label: 'ratings studied' },
  { value: '270K', label: 'MovieLens users' },
  { value: '45K', label: 'films in the catalog' },
  { value: '13K', label: 'films the hybrid ranks' },
];

const PIPELINE = [
  { title: 'Films you like', text: 'A few favorites are enough. No rating history needed.' },
  { title: 'EASE + Mult-VAE', text: 'A linear model and a neural network each score every film.' },
  { title: 'Your preferences', text: 'Recent popularity, chosen genres and languages adjust the order.' },
  { title: 'Your list', text: 'Each pick can say which of your films led to it.' },
];

const UNDER_THE_HOOD = [
  {
    icon: Database, label: 'Dataset', title: 'MovieLens ratings and film metadata',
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
    icon: Layers, label: 'Machine learning', title: 'From a baseline to an item model',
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
    icon: BrainCircuit, label: 'Neural models', title: 'A network that works for new users',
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
  ['Web app', 'React single-page app with a preview that needs no account'],
  ['API', 'Flask REST service, JWT sign-in and a separate admin console'],
  ['Protection', 'Rate limits, input validation and request size caps'],
  ['Delivery', 'Tests and a container start check in GitHub Actions, deploy on merge'],
  ['Hosting', 'Docker Compose and nginx on AWS EC2, HTTPS with automatic renewal'],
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
    <figure className="landing-results">
      <h3>How well the lists rank what people liked next</h3>
      <ul>
        {rows.map((row, index) => (
          <li key={row.label}>
            <span>{row.label}</span>
            <span className="landing-bar" aria-hidden="true">
              <span className={index === rows.length - 1 ? 'best' : ''} style={{ width: `${(row.score / best) * 100}%` }} />
            </span>
            <strong>{row.score.toFixed(3)}</strong>
          </li>
        ))}
      </ul>
      <figcaption>
        NDCG@10, higher is better. Offline test on {results.reportUsers.toLocaleString('en-US')} held-out
        users who each show 5 liked films. It is not a live A/B test, and the neural model adds
        only a little over EASE.
      </figcaption>
    </figure>
  );
}

export default function LandingPage() {
  return (
    <div className="landing page-enter">
      <header className="landing-header">
        <Link to="/" className="landing-brand" aria-label="Movie Recommendation Engine home"><Brand /></Link>
        <nav className="landing-header-links" aria-label="Landing page navigation">
          <a href="#how-it-works">How it works</a>
          <a href="#under-the-hood">Under the hood</a>
          <a href="#engineering">Engineering</a>
          <a href={REPO} target="_blank" rel="noopener noreferrer">GitHub</a>
        </nav>
        <Link to="/login" className="btn btn-outline btn-sm">Sign In</Link>
      </header>

      <main>
        <section className="landing-hero">
          <span className="landing-badge">A machine learning and software engineering portfolio project</span>
          <h1 className="landing-title">Find your next <span>favorite film.</span></h1>
          <p className="landing-sub">
            Tell us a few films you love and get recommendations in seconds, from a hybrid of
            classic machine learning and a neural network.
          </p>
          <div className="landing-cta">
            <Link to="/register" className="btn btn-primary btn-lg">Create your profile <ArrowRight size={18} /></Link>
            <Link to="/preview" className="btn btn-secondary btn-lg"><Play size={17} /> Try the preview</Link>
            <Link to="/login" className="btn btn-outline btn-lg"><LogIn size={17} /> Sign in to your account</Link>
          </div>
          <p className="landing-cta-note">The preview works without an account.</p>

          <dl className="landing-stats">
            {STATS.map(stat => (
              <div key={stat.label}><dt>{stat.label}</dt><dd>{stat.value}</dd></div>
            ))}
          </dl>
        </section>

        <section id="how-it-works" className="landing-section">
          <span className="landing-section-label">HOW IT WORKS</span>
          <h2>From a few favorites to a ranked list</h2>
          <ol className="landing-pipeline">
            {PIPELINE.map((step, index) => (
              <li key={step.title}>
                <span>{index + 1}</span>
                <strong>{step.title}</strong>
                <p>{step.text}</p>
              </li>
            ))}
          </ol>
        </section>

        <section id="under-the-hood" className="landing-section">
          <span className="landing-section-label">UNDER THE HOOD</span>
          <h2>The data and the models</h2>
          <div className="landing-cards">
            {UNDER_THE_HOOD.map(card => {
              const Icon = card.icon;
              return (
                <article key={card.label} className="landing-card">
                  <span className="landing-card-kicker"><Icon size={18} /> {card.label}</span>
                  <h3>{card.title}</h3>
                  <ul>{card.points.map(point => <li key={point}>{point}</li>)}</ul>
                  <div className="landing-card-links">
                    {card.links.map(link => (
                      <a key={link.href} href={link.href} target="_blank" rel="noopener noreferrer">
                        {link.text} <ArrowUpRight size={14} />
                      </a>
                    ))}
                  </div>
                </article>
              );
            })}
          </div>
          <Results />
        </section>

        <section id="engineering" className="landing-section">
          <span className="landing-section-label">ENGINEERING</span>
          <h2>Built to run, not only to train</h2>
          <dl className="landing-engineering">
            {ENGINEERING.map(([term, detail]) => (
              <div key={term}><dt><Server size={16} /> {term}</dt><dd>{detail}</dd></div>
            ))}
          </dl>
          <div className="landing-card-links">
            <a href={`${DOCS}/architecture/system_architecture.md`} target="_blank" rel="noopener noreferrer">System architecture <ArrowUpRight size={14} /></a>
            <a href={REPO} target="_blank" rel="noopener noreferrer">Source code <ArrowUpRight size={14} /></a>
          </div>
        </section>

        <section className="landing-bottom-cta">
          <h2>Your next great watch starts with a few favorites.</h2>
          <div className="landing-cta">
            <Link to="/preview" className="btn btn-outline btn-lg">See it work</Link>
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
