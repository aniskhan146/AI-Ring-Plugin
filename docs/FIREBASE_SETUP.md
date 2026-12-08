# Firebase Spark Setup (100% Free Forever)

AI Ring uses **only** Firebase Authentication + Cloud Firestore on the **Spark (Free) Plan**. No paid Blaze plan, Cloud Functions, or Firebase Storage is required.

## 1. Create a Free Firebase Project
1. Go to [Firebase Console](https://console.firebase.google.com/) and create a project (Spark Free Plan).
2. Enable **Authentication → Google Sign-In** (for the AI Ring Android app).
3. Create a **Cloud Firestore** database (Production mode, nearest region e.g. `asia-southeast1`).

## 2. Deploy Security Rules & Indexes
```bash
cd firebase
cp .firebaserc.example .firebaserc
# Edit .firebaserc with your Firebase project ID
npx firebase-tools login
npx firebase-tools deploy --only firestore:rules,firestore:indexes
```

## 3. Generate Service Account Key (Local Only)
1. Firebase Console → **Project Settings → Service Accounts → Generate new private key**.
2. Save the downloaded JSON as `serviceAccountKey.json` in your local `ai-ring-plugin/` directory.
3. **NEVER commit `serviceAccountKey.json` to GitHub** (it is already ignored in `.gitignore`).
