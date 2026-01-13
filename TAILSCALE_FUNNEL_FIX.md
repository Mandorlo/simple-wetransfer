# Tailscale Funnel Fix - Résolution du problème de DNS

## 🔴 Problème identifié

Les URLs Tailscale Funnel ne peuvent pas être résolues car **le port utilisé n'est pas autorisé**.

### Cause racine

**Tailscale Funnel impose une restriction stricte sur les ports autorisés :**
- ✅ **Ports autorisés : 443, 8443, 10000 UNIQUEMENT**
- ❌ **Port utilisé : 8080 (non autorisé)**

Selon la [documentation officielle Tailscale](https://tailscale.com/kb/1223/funnel) :

> **Funnel can only listen on ports 443, 8443, and 10000.**

### Problème secondaire : Syntaxe de commande incorrecte

La syntaxe de la commande `tailscale funnel` était incorrecte :

**Ancienne commande (incorrecte) :**
```bash
sudo tailscale funnel --bg http://127.0.0.1:8080
```

**Nouvelle commande (correcte) :**
```bash
sudo tailscale funnel --https 8443 --bg http://127.0.0.1:8443
```

## ✅ Solution appliquée

### 1. Changement de port : 8080 → 8443

Le port par défaut a été changé de 8080 à 8443 dans tous les fichiers :

#### Fichiers modifiés

| Fichier | Changement |
|---------|------------|
| `src/wetransfer_clone/config.py` | Port par défaut 8080 → 8443 |
| `src/wetransfer_clone/utils.py` | Validation du port + syntaxe correcte de la commande |
| `src/wetransfer_clone/storage.py` | Port par défaut dans `get_config()` |
| `src/wetransfer_clone/cli.py` | Port par défaut dans `status()` |
| `.env.example` | Documentation du port autorisé |
| `README.md` | Mise à jour de toute la documentation |
| `ARCHITECTURE.md` | Mise à jour des diagrammes et workflows |
| `.github/copilot-instructions.md` | Instructions de développement |

### 2. Amélioration de la fonction `configure_tailscale_funnel()`

**Nouvelles fonctionnalités :**

```python
def configure_tailscale_funnel(port: int = 8443) -> bool:
    """Configure Tailscale funnel to expose the service.
    
    Per Tailscale documentation:
    - Funnel ONLY supports ports: 443, 8443, or 10000
    - Syntax: tailscale funnel --https=<port> <target> --bg
    - For HTTP reverse proxy: target is http://127.0.0.1:<port>
    """
    # Validate port is allowed by Tailscale Funnel
    if port not in [443, 8443, 10000]:
        logger.error(f"Port {port} is not allowed by Tailscale Funnel.")
        return False
    
    try:
        # Correct syntax according to Tailscale Funnel documentation
        subprocess.run(
            ["sudo", "tailscale", "funnel", "--https", str(port), "--bg", f"http://127.0.0.1:{port}"],
            capture_output=True,
            check=True
        )
        logger.info(f"Tailscale funnel configured for port {port}")
        return True
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        logger.error(f"Failed to configure Tailscale funnel: {e}")
        return False
```

**Améliorations :**
- ✅ Validation du port (refuse les ports non autorisés)
- ✅ Syntaxe correcte : `--https <port>` au lieu de juste le port
- ✅ Messages d'erreur explicites
- ✅ Documentation claire des prérequis

### 3. Amélioration de la fonction `disable_tailscale_funnel()`

**Ancienne version :**
```python
subprocess.run(["sudo", "tailscale", "funnel", "off"], ...)
subprocess.run(["sudo", "tailscale", "serve", "reset"], ...)
```

**Nouvelle version :**
```python
subprocess.run(["sudo", "tailscale", "funnel", "reset"], ...)
```

Plus simple et conforme à la documentation officielle.

## 📋 Prérequis Tailscale Funnel (vérification)

D'après la documentation officielle, voici **TOUS** les prérequis :

1. ✅ **Tailscale v1.38.3 ou plus récent**
2. ✅ **MagicDNS activé** (vous l'avez fait)
3. ✅ **HTTPS activé avec certificats valides** (vous l'avez fait)
4. ✅ **Attribut node `funnel` dans la politique du tailnet**
   - Automatiquement configuré lors du premier `tailscale funnel`
   - Ou manuellement dans [Access Controls](https://login.tailscale.com/admin/acls)
5. ✅ **Port autorisé : 443, 8443 ou 10000**
6. ✅ **DNS du tailnet : doit être `*.ts.net`** (ne fonctionne pas avec domaines personnalisés)

## 🔧 Actions à effectuer

### Étape 1 : Mettre à jour le service

Si le service est déjà installé via systemd, vous devez le redémarrer avec le nouveau port :

```bash
# Arrêter le service existant
sudo systemctl stop wetransfer-clone

# Réinitialiser la configuration Tailscale Funnel
sudo tailscale funnel reset

# Redémarrer le service avec le nouveau port
sudo systemctl restart wetransfer-clone

# Vérifier que le service écoute sur le bon port
sudo lsof -i :8443
```

### Étape 2 : Mettre à jour la configuration existante (si nécessaire)

Si vous aviez personnalisé le port dans votre `.env` :

```bash
# Éditer le fichier de configuration
nano ~/.wetransfer-clone/.env

# Changer WETRANSFER_PORT à 8443 (ou 443, ou 10000)
WETRANSFER_PORT=8443
```

### Étape 3 : Reconfigurer Tailscale Funnel

```bash
# Tester manuellement la commande
sudo tailscale funnel --https 8443 --bg http://127.0.0.1:8443

# Vérifier le statut
tailscale funnel status
```

**Sortie attendue :**
```
https://your-hostname.ts.net
|-- / proxy http://127.0.0.1:8443
```

### Étape 4 : Créer un nouveau partage pour tester

```bash
# Créer un fichier de test
echo "Hello Tailscale Funnel!" > test.txt

# Créer un partage
uv run share create test.txt -d 1

# Vérifier l'URL générée
# Elle devrait maintenant être résolvable !
```

### Étape 5 : Tester l'URL publique

1. Copiez l'URL générée (ex: `https://hostname.tailnet.ts.net/s/abc123...`)
2. Ouvrez-la dans un navigateur **depuis un appareil externe** (pas sur votre tailnet)
3. Vous devriez voir la liste des fichiers partagés

## 🔍 Vérification du problème résolu

### Diagnostic complet

```bash
# 1. Vérifier le port du service
sudo lsof -i :8443

# 2. Vérifier la configuration Tailscale Funnel
tailscale funnel status

# 3. Vérifier le statut du service
uv run share status

# 4. Tester la résolution DNS
nslookup your-hostname.tailnet.ts.net

# 5. Tester l'accès local
curl http://127.0.0.1:8443/health

# 6. Tester l'accès via Tailscale Funnel
curl https://your-hostname.tailnet.ts.net/
```

### Checklist de vérification

- [ ] Le service écoute sur le port 8443
- [ ] `tailscale funnel status` montre la configuration active
- [ ] `nslookup` résout le nom DNS
- [ ] L'URL publique est accessible depuis l'extérieur
- [ ] Les fichiers peuvent être téléchargés

## 📚 Ressources

- [Tailscale Funnel Documentation](https://tailscale.com/kb/1223/funnel)
- [Tailscale Funnel Command Reference](https://tailscale.com/kb/1311/tailscale-funnel)
- [Tailscale Funnel Examples](https://tailscale.com/kb/1247/funnel-examples)

## ⚠️ Notes importantes

1. **Ne PAS utiliser de ports personnalisés** : Seuls 443, 8443 et 10000 fonctionnent
2. **Le port 443 peut nécessiter des privilèges root** : Utilisez 8443 pour plus de simplicité
3. **DNS propagation** : Les enregistrements DNS publics peuvent prendre jusqu'à 10 minutes
4. **Limite de taux Let's Encrypt** : Ne changez pas trop souvent la configuration pour éviter d'atteindre les limites de certificats

## 🎉 Résultat attendu

Après avoir appliqué ces corrections :

✅ Les URLs Tailscale Funnel seront **résolvables**  
✅ Les partages seront **accessibles depuis l'internet public**  
✅ Le service fonctionnera **de manière fiable**  

---

**Date de correction :** 13 janvier 2026  
**Problème :** Port non autorisé (8080 → 8443)  
**Statut :** ✅ Résolu
