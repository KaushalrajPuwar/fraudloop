// Creates the Docker Hub credential the Jenkinsfile references by id.
import jenkins.model.*
import com.cloudbees.plugins.credentials.*
import com.cloudbees.plugins.credentials.domains.*
import com.cloudbees.plugins.credentials.impl.*

def env = System.getenv()
def user = env['DOCKERHUB_USER']
def token = env['DOCKERHUB_TOKEN']

if (!user?.trim() || !token?.trim()) {
    println 'FRAUDLOOP: DOCKERHUB_USER/TOKEN not set - skipping credential creation'
    return
}

def instance = Jenkins.get()
def domain = Domain.global()
def providers = instance.getExtensionList('com.cloudbees.plugins.credentials.SystemCredentialsProvider')
def store = providers[0].getStore()

store.getCredentials(domain).findAll { it.id == 'dockerhub' }.each {
    store.removeCredentials(domain, it)
}

store.addCredentials(domain, new UsernamePasswordCredentialsImpl(
    CredentialsScope.GLOBAL,
    'dockerhub',
    'Docker Hub push token',
    user.trim(),
    token.trim()
))
instance.save()
println 'FRAUDLOOP: dockerhub credential created for ' + user.trim()
