// Creates the admin account and turns on security, so Jenkins is usable on a
// fresh volume without going through the setup wizard.
import jenkins.model.*
import hudson.security.*

def env = System.getenv()
def user = env['JENKINS_ADMIN_USER'] ?: 'admin'
def pass = env['JENKINS_ADMIN_PASSWORD'] ?: 'fraudloop-admin'

def instance = Jenkins.get()

def realm = new HudsonPrivateSecurityRealm(false)
if (realm.getUser(user) == null) {
    realm.createAccount(user, pass)
    println 'FRAUDLOOP: created admin user ' + user
}

instance.setSecurityRealm(realm)

def strategy = new FullControlOnceLoggedInAuthorizationStrategy()
strategy.setDenyAnonymousReadAccess(true)
instance.setAuthorizationStrategy(strategy)

instance.save()
println 'FRAUDLOOP: security configured'
