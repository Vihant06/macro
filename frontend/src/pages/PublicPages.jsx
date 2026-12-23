import React from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import './PublicPages.css';

const features = [
  ['restaurant', 'Food and macros', 'Log meals and see how your calories, protein, carbs, and fats add up against your daily targets.'],
  ['fitness_center', 'Workout tracking', 'Record exercises and sets to keep track of your training.'],
  ['psychology', 'AI Coach', 'Ask about meals, workouts, or your macro goals, and return to earlier chats when you need them.'],
];

function PublicLayout({ children }) {
  const { user } = useAuth();
  return (
    <div className="public-site">
      <header className="public-nav">
        <Link className="public-brand" to="/home"><img src="/micro-icon.png" width="36" height="36" alt="" />Macros</Link>
        <Link to={user ? '/' : '/login'}>{user ? 'Dashboard' : 'Sign in'}</Link>
      </header>
      {children}
      <footer className="public-footer">
        <span>Macros</span>
        <Link to="/privacy">Privacy Policy</Link>
      </footer>
    </div>
  );
}

export function PublicHome() {
  const { user } = useAuth();
  return (
    <PublicLayout>
      <main>
        <section className="public-hero" aria-labelledby="public-heading">
          <div>
            <h1 id="public-heading">Track your food.<br />Build your routine.</h1>
            <p>Macros brings meal logging, workout tracking, and an AI Coach into one fitness app.</p>
            <Link className="public-action" to={user ? '/' : '/signup'}>{user ? 'Open dashboard' : 'Create an account'}</Link>
          </div>
          <img src="/micro-icon.png" width="192" height="192" alt="Macros dumbbell logo" />
        </section>
        <section className="public-features" aria-label="Macros features">
          {features.map(([icon, title, description]) => (
            <article key={title}>
              <span className="material-symbols-outlined" aria-hidden="true">{icon}</span>
              <h2>{title}</h2>
              <p>{description}</p>
            </article>
          ))}
        </section>
      </main>
    </PublicLayout>
  );
}

export function PrivacyPolicy() {
  return (
    <PublicLayout>
      <main className="public-policy">
        <h1>Privacy Policy</h1>
        <p>This policy explains how Macros handles account, fitness, and Coach information.</p>

        <h2>Account information and Google sign-in</h2>
        <p>When you choose Google sign-in, Google and Supabase Auth handle the sign-in flow. Macros uses your Google account identifier, email address, and basic profile information such as your name to create or recognize your Macros account and display your name. Your Google password is entered only on Google’s sign-in page. Macros requests basic identity access and does not request access to Gmail, Drive, or Calendar.</p>
        <p>Supabase stores authentication and account information and provides the session used to sign you in. The app stores the session in your browser so you can stay signed in. Macros uses Google account data for sign-in and account display. It does not sell Google account data, use it for advertising, or send it to Coach models for training.</p>

        <h2>Fitness records and Coach conversations</h2>
        <p>Macros stores the profile details you enter, macro targets, food and workout records, and Coach conversations in Supabase so they are available when you sign in again. If you use Coach, the backend processes your prompt and relevant prior messages or fitness details. Some requests send this context to configured AI providers, which can include Groq, Google’s Gemini API, NVIDIA, or OpenRouter, to generate replies. Avoid including information you do not want processed as part of your request.</p>
        <p>Food and exercise searches can send search terms to nutrition and exercise data providers. Vercel hosts the website, Render runs the backend, and service providers may process technical request information such as IP addresses and errors to operate their services.</p>

        <h2>Retention and your choices</h2>
        <p>Macros keeps account records, fitness logs, and saved conversations to provide those features. Signing out ends your local session and leaves your stored records available when you return. You can update profile details in Macros, revoke Google sign-in access in your Google Account, or contact us to request access to, correction of, or deletion of your Macros data.</p>

        <h2>Contact</h2>
        <p>For privacy questions or requests, email <a href="mailto:46vihantmhabadi@gmail.com">Macros support</a>.</p>
      </main>
    </PublicLayout>
  );
}
