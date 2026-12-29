# Purpose

These pages let users log in and create an account. Every other page needs a logged-in user; each user sees only their own journal, targets, workouts, private foods and favorites.

# Page structure
– the header shows only the app name (no menu) until the user logs in, and the `CS | EN` language switch (docs/overview/PRODUCT.md)
– one small window in the middle of the page: the title, the fields, the button, and a link to the other page

# Key elements – their content and behavior
### Log in (`/login`)
– `Username or email` and `Password`
– `Log in` → Home
– `No account yet? Register` → the register page

### Register (`/register`)
– `Name` – at most 100 characters
– `Username` – at most 40 characters, unique, can't contain "@" (so it can't be mistaken for an email)
– `Email` – unique, stored in lowercase
– `Password` and `Confirm password` – at least 8 characters, both the same; stored only as a hash
– `Register` → logged in, then Settings, where the profile and the nutrient targets are set
– `Already have an account? Log in` → the login page

### Log out
– the last item of the menu; ends the session and goes to the login page

# Edge cases
– all fields are required
– usernames and emails are compared without case (e.g. "Test" is the same username as "test")
– a wrong username, email or password → "Wrong username, email or password" (it doesn't say which one), the typed username or email stays
– a register error (e.g. "This username is taken", "This email already has an account", "The passwords don't match") is shown under the fields; the typed values stay, the passwords are cleared
– a user stays logged in for 30 days, also after the browser is closed
– a page opened without being logged in goes to the login page; if the session ends while a page is open, the page goes to the login page at its next request
– there is no password reset by email yet
