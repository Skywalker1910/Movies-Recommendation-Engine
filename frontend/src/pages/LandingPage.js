import React from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight, ArrowUpRight, BarChart3, BookOpen, ChevronDown, Database,
  Film, Heart, Layers, Play, Sparkles,
} from 'lucide-react';
import Brand from '../components/Brand';

const DOCS = 'https://github.com/Skywalker1910/Movies-Recommendation-Engine/blob/main/documents/data_science';

const RESEARCH = [
  {
    number: '01', icon: Database, label: 'Dataset', title: 'Ratings and movie metadata',
    summary: 'MovieLens ratings, TMDB movie information, and IMDb enrichment form the research catalog.',
    detail: 'The source snapshot contains about 26 million ratings. Cleaning produces 45,433 movies with titles, genres, overviews, and linked identifiers. The catalog is a historical snapshot, not a live feed of every new release.',
    href: `${DOCS}/01_eda_movielens.md`, link: 'Explore the dataset',
  },
  {
    number: '02', icon: BookOpen, label: 'Content model', title: 'Find similar films with TF-IDF',
    summary: 'The app can find related movies from their descriptions and other content signals.',
    detail: 'TF-IDF turns overviews, genres, cast, directors, and keywords into movie vectors. Cosine similarity finds relevant titles, including when a visitor has no MovieLens rating history.',
    href: `${DOCS}/05_content_based.md`, link: 'Read the content model notes',
  },
  {
    number: '03', icon: Layers, label: 'Machine learning', title: 'Collaborative model experiments',
    summary: 'FunkSVD learns rating patterns; NeuMF explores a neural approach to the same task.',
    detail: 'FunkSVD uses user and movie factors to estimate ratings for MovieLens users in the training data. NeuMF was evaluated in the research, but its saved checkpoint is not currently loaded by the application.',
    href: `${DOCS}/07_matrix_factorization.md`, link: 'Read the FunkSVD results',
    secondHref: `${DOCS}/08_neural_network.md`, secondLink: 'Read the NeuMF results',
  },
  {
    number: '04', icon: BarChart3, label: 'Statistical ranking', title: 'A confidence-aware baseline',
    summary: 'A Bayesian popularity score helps rank films when personal signals are sparse.',
    detail: 'The score balances average ratings with the number of votes, reducing the effect of a high rating based on very few votes. The serving ranker blends available collaborative, content, genre, and popularity signals.',
    href: `${DOCS}/04_preprocessing.md`, link: 'Read the ranking method',
    secondHref: `${DOCS}/09_hybrid_model.md`, secondLink: 'See the hybrid design',
  },
];

const FEATURES = [
  { icon: Play, title: 'Preview without an account', description: 'Choose a few films or genres and see how recommendations respond.', href: '/preview', action: 'Try the preview' },
  { icon: Heart, title: 'Make it yours', description: 'Save favorite films and genres so your recommendations start with your taste.', href: '/register', action: 'Create a profile' },
  { icon: Film, title: 'Keep track of films', description: 'Mark movies as watched, explore details, and shape what appears next.', href: '/register', action: 'Get started' },
];

function ResearchCard({ card }) {
  const Icon = card.icon;
  return (
    <details className="landing-research-card">
      <summary>
        <span className="landing-research-top"><span className="landing-research-icon"><Icon size={22} /></span><span>{card.number} / {card.label}</span></span>
        <span className="landing-research-title">{card.title}</span>
        <span className="landing-research-summary">{card.summary}</span>
        <span className="landing-research-expand">Explore details <ChevronDown size={16} /></span>
      </summary>
      <div className="landing-research-detail">
        <p>{card.detail}</p>
        <div className="landing-research-links">
          <a href={card.href} target="_blank" rel="noopener noreferrer">{card.link} <ArrowUpRight size={14} /></a>
          {card.secondHref && <a href={card.secondHref} target="_blank" rel="noopener noreferrer">{card.secondLink} <ArrowUpRight size={14} /></a>}
        </div>
      </div>
    </details>
  );
}

export default function LandingPage() {
  return (
    <div className="landing page-enter">
      <header className="landing-header">
        <Link to="/" className="landing-brand" aria-label="Movie Recommendation Engine home"><Brand /></Link>
        <nav className="landing-header-links" aria-label="Landing page navigation">
          <a href="#how-it-works">How it works</a>
          <a href="#research">The research</a>
        </nav>
        <Link to="/login" className="btn btn-outline btn-sm">Sign In</Link>
      </header>

      <main>
        <section className="landing-hero">
          <div className="landing-hero-copy">
            <span className="landing-badge"><Sparkles size={14} /> Discover films that fit your taste</span>
            <h1 className="landing-title">Find your next <span>favorite film.</span></h1>
            <p className="landing-sub">Choose a few genres and movies you love. We will use them to find films worth exploring, even if you are new here.</p>
            <div className="landing-cta">
              <Link to="/register" className="btn btn-primary btn-lg">Create your profile <ArrowRight size={18} /></Link>
              <Link to="/preview" className="btn btn-outline btn-lg">Try a preview</Link>
            </div>
            <p className="landing-cta-note">The preview works without an account.</p>
          </div>

          <div className="landing-demo" aria-label="Example of the profile setup">
            <div className="landing-demo-head"><span className="landing-demo-dot" /> Your movie taste <span>Example profile</span></div>
            <div className="landing-demo-content">
              <span className="landing-demo-kicker">START WITH WHAT YOU LOVE</span>
              <h2>Pick your favorites.</h2>
              <p>A few choices are enough to begin.</p>
              <div className="landing-demo-chips"><span>Science Fiction</span><span>Thriller</span><span>Adventure</span></div>
              <div className="landing-demo-picks"><span><Heart size={15} /> Favorite films</span><strong>3 selected</strong></div>
              <div className="landing-demo-result"><Sparkles size={18} /><div><strong>Your recommendations</strong><span>Built from the preferences you choose</span></div><ArrowRight size={18} /></div>
            </div>
          </div>
        </section>

        <section id="how-it-works" className="landing-steps" aria-label="How it works">
          <div><span>01</span><strong>Choose your taste</strong><p>Select genres and a few favorite films.</p></div>
          <div><span>02</span><strong>Explore your picks</strong><p>See recommendations and what connects them to your choices.</p></div>
          <div><span>03</span><strong>Keep refining</strong><p>Save favorites and mark films you have watched.</p></div>
        </section>

        <section id="research" className="landing-section landing-research">
          <div className="landing-section-head">
            <div><span className="landing-section-label">UNDER THE HOOD</span><h2>Research behind the recommendations</h2><p>Explore the data and methods used to build this graduate project.</p></div>
            <a href="https://github.com/Skywalker1910/Movies-Recommendation-Engine/tree/main/documents" target="_blank" rel="noopener noreferrer" className="landing-section-link">All documentation <ArrowUpRight size={16} /></a>
          </div>
          <div className="landing-research-grid">{RESEARCH.map(card => <ResearchCard key={card.number} card={card} />)}</div>
        </section>

        <section className="landing-section landing-features-section">
          <div className="landing-section-head"><div><span className="landing-section-label">IN THE APP</span><h2>Make movie night easier</h2><p>Start quickly, explore at your own pace, and keep your list in one place.</p></div></div>
          <div className="landing-features">
            {FEATURES.map(feature => {
              const Icon = feature.icon;
              return <article key={feature.title} className="feature-card"><span className="feature-icon"><Icon size={22} /></span><h3>{feature.title}</h3><p>{feature.description}</p><Link to={feature.href}>{feature.action} <ArrowRight size={15} /></Link></article>;
            })}
          </div>
        </section>

        <section className="landing-bottom-cta"><div><span className="landing-section-label">READY TO EXPLORE?</span><h2>Your next great watch starts with a few favorites.</h2></div><Link to="/register" className="btn btn-primary btn-lg">Get started <ArrowRight size={18} /></Link></section>
      </main>

      <footer className="landing-footer"><Brand /><span>Movie Recommendation Engine · Flask · React · scikit-learn · PyTorch</span><a href="https://github.com/Skywalker1910/Movies-Recommendation-Engine" target="_blank" rel="noopener noreferrer">GitHub <ArrowUpRight size={14} /></a></footer>
    </div>
  );
}
