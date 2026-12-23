# Developer Setup
```
python -m unittest test_aronic
python -m unittest discover -s tests
node --check <(sed -n '/<script>/,/<\\/script>/p' index.html) # ya JS extract karke
```
Secrets env/keyring mein rakho, repo mein kabhi nahi. Mock API tests ko
live integration test na kaho.
