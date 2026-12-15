// Creates both pipeline jobs pointing at the repository.
import jenkins.model.*
import org.jenkinsci.plugins.workflow.job.WorkflowJob
import org.jenkinsci.plugins.workflow.cps.CpsScmFlowDefinition
import hudson.plugins.git.*

def env = System.getenv()
def repoUrl = env['FRAUDLOOP_REPO'] ?: 'https://github.com/KaushalrajPuwar/fraudloop.git'

def instance = Jenkins.get()

def specs = [
    [name: 'fraudloop',       script: 'jenkins/Jenkinsfile',       desc: 'FraudLoop delivery pipeline'],
    [name: 'fraudloop-drift', script: 'jenkins/Jenkinsfile.drift', desc: 'Scheduled drift detection'],
]

specs.each { spec ->
    def job = instance.getItemByFullName(spec.name, WorkflowJob)
    if (job == null) {
        job = instance.createProject(WorkflowJob, spec.name)
    }
    job.setDescription(spec.desc)

    def scm = new GitSCM(
        GitSCM.createRepoList(repoUrl, null),
        [new BranchSpec('*/reverent')],
        false, [], null, null, []
    )
    def definition = new CpsScmFlowDefinition(scm, spec.script)
    definition.setLightweight(true)
    job.setDefinition(definition)
    job.save()
    println 'FRAUDLOOP: job ' + spec.name + ' -> ' + spec.script
}
